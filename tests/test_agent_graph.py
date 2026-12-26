"""The agent's safety rules, with fake models: nothing leaves the machine for
restricted notes, no answer without evidence, one patient per answer, and
nothing carried over that should not be."""
import pytest

from agent import graph, llm

DEMO = [{'subject_id': 90000001, 'hadm_id': 29000001}] * 2 + [{'subject_id': 90000002, 'hadm_id': 29000002}] * 2
REAL = [{**p, 'hadm_id': p['hadm_id'] - 9000000} for p in DEMO]
CHUNKS = [
    '[Discharge Diagnosis] Community acquired pneumonia in a 68 year old.',
    '[Discharge Medications] 1. Levofloxacin 750 mg PO daily 2. Metformin 1000 mg PO BID',
    '[Discharge Diagnosis] Acute decompensated heart failure in a 74 year old.',
    '[Discharge Medications] 1. Furosemide 60 mg PO daily 2. Apixaban 5 mg PO BID',
]


@pytest.fixture
def agent(monkeypatch):
    """run(question, ...) through the real graph with stand-ins for the models."""
    monkeypatch.setattr(graph, '_sessions', graph.OrderedDict())
    monkeypatch.setattr(graph.config, 'GEMINI_API_KEY', '')
    monkeypatch.setattr(graph, 'score_notes', lambda *a: {})
    monkeypatch.setattr(graph, 'generate_answer', lambda *a: pytest.fail('generator called directly'))
    monkeypatch.setattr(graph, 'fda_label_tool', lambda name: None)
    monkeypatch.setattr(graph, 'quoted_answer', lambda evidence: None)
    monkeypatch.setattr(graph.verifier, 'support', lambda passages, claims: [1.0] * len(claims))

    def retrieve(question, model, index, chunks, provenance, k, note_filter, short):
        return [{'chunk_text': c, 'chunk_idx': i, 'score': 0.5, **p}
                for i, (c, p) in enumerate(zip(chunks, provenance)) if str(p['hadm_id']) == note_filter]
    monkeypatch.setattr(graph, 'retrieve_chunks', retrieve)
    drafts = {}
    monkeypatch.setattr(graph, 'hybrid_answer', lambda evidence, gen: (drafts['next'], False))

    class Agent:
        def load(self, provenance):
            monkeypatch.setattr(graph, '_compiled_graph', graph.build_graph(None, None, CHUNKS, provenance, None))

        def ask(self, question, draft='Discharged on levofloxacin 750 mg daily.', thread='t', **kwargs):
            drafts['next'] = draft
            return graph.run_turn(question, thread, **kwargs)
    built = Agent()
    built.load(DEMO)
    return built


class FakeGemini:
    def __init__(self, reply):
        self.sent, self.reply, self.models = [], reply, self

    def generate_content(self, model, contents, config):
        self.sent.append(contents)
        return type('Response', (), {'text': self.reply})


def use_gemini(monkeypatch, reply='{"route": "retrieve"}'):
    client = FakeGemini(reply)
    monkeypatch.setattr(llm.config, 'GEMINI_API_KEY', 'key')
    monkeypatch.setattr(llm, '_client', client)
    monkeypatch.setattr(llm, '_client_checked', True)
    return client


def test_gemini_is_never_called_for_notes_that_are_not_fabricated(agent, monkeypatch):
    client = use_gemini(monkeypatch)
    monkeypatch.setattr(graph.config, 'ENABLE_EXTERNAL_REFLECTION', True)
    for provenance in (REAL, DEMO[:2] + REAL[2:]):   # one restricted note is enough
        agent.load(provenance)
        agent.ask('What was the pneumonia patient discharged on?')
        assert not llm.enabled()
        assert llm.gemini_clarify('q') is None and llm.gemini_reflect_structure('q', 'a') is None
    assert client.sent == []


def test_gemini_sees_earlier_questions_but_no_answers(agent, monkeypatch):
    client = use_gemini(monkeypatch)
    agent.ask('What was the pneumonia patient discharged on?')
    agent.ask('And what was the diagnosis?', draft='Community acquired pneumonia.')
    assert 'What was the pneumonia patient discharged on?' in client.sent[-1]
    assert 'evofloxacin' not in ' '.join(client.sent)


@pytest.mark.parametrize('question', ['What is the usual dose of warfarin?', 'What is the usual dose of zyxomycin?'])
def test_missing_label_gives_no_dose(agent, question):
    state = agent.ask(question)
    assert state['route'] == 'dosage' and state['final_answer'] == graph.NO_LABEL_TEXT
    assert not state.get('reflection') and not state['citations']


def test_only_a_known_drug_name_reaches_openfda(agent, monkeypatch):
    asked = []
    monkeypatch.setattr(graph, 'fda_label_tool', lambda name: asked.append(name))
    agent.ask('What is the maximum dose of warfarin?')
    agent.ask('What is the usual dose of zyxomycin?')
    assert asked == ['warfarin']


def test_question_about_the_assistant_is_not_generated(agent, monkeypatch):
    use_gemini(monkeypatch, '{"route": "direct"}')
    state = agent.ask('Who are you and what can you do?')
    assert state['final_answer'] == graph.ABOUT_TEXT and not state.get('reflection')


def test_recorded_dose_goes_to_the_note_even_if_gemini_says_label(agent, monkeypatch):
    use_gemini(monkeypatch, '{"route": "dosage", "drug_name": "furosemide"}')
    state = agent.ask('What dose of furosemide was the heart failure patient discharged on?', 'Furosemide 60 mg daily.')
    assert state['route'] == 'retrieve' and state['final_answer'] == 'Furosemide 60 mg daily.'


def test_answer_uses_one_patient_only(agent):
    state = agent.ask('What was the pneumonia patient discharged on?')
    assert state['note_id'] == '29000001'
    assert {c['hadm_id'] for c in state['citations']} == {29000001}
    assert agent.ask('What was the pneumonia patient discharged on?', 'Furosemide 60 mg daily.',
                     thread='u')['final_answer'] == graph.REFUSAL_TEXT


def test_vague_question_asks_and_the_reply_completes_it(agent):
    first = agent.ask('What medications were prescribed at discharge?')
    assert first['needs_clarification'] and not first['citations']
    second = agent.ask('pneumonia')
    assert second['note_id'] == '29000001' and 'medications' in second['question']


def test_follow_up_keeps_the_patient_and_a_new_one_replaces_it(agent):
    agent.ask('What was the pneumonia patient discharged on?')
    assert agent.ask('What was the diagnosis?', 'Community acquired pneumonia.')['note_id'] == '29000001'
    assert agent.ask('And the heart failure patient?', 'Furosemide 60 mg daily.')['note_id'] == '29000002'
    assert agent.ask('What was the diagnosis?', thread='other')['needs_clarification']


def test_chosen_note_overrides_the_wording(agent):
    assert agent.ask('What was the diagnosis?', 'Heart failure.', note_id='29000002')['note_id'] == '29000002'


def test_earlier_check_does_not_show_on_a_later_turn(agent, monkeypatch):
    agent.ask('What was the pneumonia patient discharged on?', 'Furosemide 60 mg daily.')
    assert not agent.ask('What was the stroke patient discharged on?').get('reflection')
    monkeypatch.setattr(graph, 'fda_label_tool', lambda name: {'drug_name': name})
    state = agent.ask('What is the usual dose of warfarin?')
    assert state['fda_result'] and not state.get('reflection') and not state['citations']


def test_rejected_draft_becomes_a_quote_when_one_fits(agent, monkeypatch):
    monkeypatch.setattr(graph, 'quoted_answer', lambda evidence: 'Levofloxacin 750 mg PO daily')
    state = agent.ask('What was the pneumonia patient discharged on?', 'Warfarin 5 mg daily.')
    assert state['final_answer'] == 'Levofloxacin 750 mg PO daily'
    assert state['reflection']['method'] == 'quoted from the note'


def test_oldest_conversation_is_forgotten_first(agent, monkeypatch):
    monkeypatch.setattr(graph.config, 'MAX_SESSIONS', 2)
    for thread in 'abc':
        agent.ask('What was the pneumonia patient discharged on?', thread=thread)
    assert list(graph._sessions) == ['b', 'c']


def test_verifier_can_reject_what_the_rules_pass_but_not_a_quote(agent, monkeypatch):
    checked = []
    monkeypatch.setattr(graph.verifier, 'support',
                        lambda passages, claims: checked.extend(claims) or [0.1] * len(claims))
    question = 'What was the pneumonia patient discharged on?'
    assert agent.ask(question, 'Levofloxacin 750 mg PO daily.')['reflection']['supported'] is True
    assert checked == []
    state = agent.ask(question, 'Discharged on levofloxacin 750 mg daily.')
    assert checked and state['final_answer'] == graph.REFUSAL_TEXT


def test_answers_still_work_without_the_verifier(agent, monkeypatch):
    monkeypatch.setattr(graph.verifier, 'support', lambda passages, claims: None)
    assert agent.ask('What was the pneumonia patient discharged on?')['reflection']['supported'] is True
