"""LangGraph orchestration of one turn:

    route -> select_note -> retrieve -> generate -> reflect -> respond
          -> dosage (FDA label) ----------------------------> respond
          -> about ------------------------------------------> respond
          -> clarify ----------------------------------------> respond

Three rules hold for every answer about a patient:

* it comes from one admission. select_note works out which, or asks;
* the generator only runs on retrieved passages. A drug with no FDA label and
  a question about the assistant get fixed replies;
* a draft the faithfulness check rejects is replaced by a quoted passage or a
  refusal. It is not regenerated: greedy decoding on the same prompt returns
  the same draft.

Conversations live in this process only (agent.graph.Session) and are gone on
restart, so the app has to run as a single worker process.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
import re
import threading

from langgraph.graph import StateGraph, END

from agent.state import AgentState
from agent.tools import fda_label_tool
from agent.reflection import claims_of, local_reflect
from agent import llm, verifier
from core.drugs import first_drug
from core.extractive import decompose, hybrid_answer, quoted_answer
from core.generation import generate_answer, is_answerable
from core.notes import NoteDirectory
from core.questions import spell_out, asks_about_drug_label, without_missing_tests
from core.retrieval import retrieve_chunks, score_notes
import config

REFUSAL_TEXT = (
    "I could not confirm this answer is fully supported by the retrieved "
    "notes -- please review the cited excerpts directly."
)

# Same wording as the generator's own refusal in core/generation.py, so the
# answerability check and the model refuse the same way.
NOT_IN_NOTES_TEXT = 'I cannot find this information in the provided notes.'

NO_LABEL_TEXT = (
    'I could not get an FDA label for that drug, so I have no dosing information to show. '
    'Check the spelling, or look it up in the official label.'
)
ABOUT_TEXT = (
    'I answer questions about discharge notes, one patient at a time, and show the passages each '
    'answer came from. I can also look up a drug\'s FDA label. I do not diagnose or recommend treatment.'
)
TOO_SHORT_TEXT = (
    "Could you say a bit more about what you'd like to know? "
    "For example, ask about one patient's diagnosis or medications, "
    "or a drug's dosage or contraindications."
)


# --- Nodes -------------------------------------------------------------

def _local_route(state: AgentState) -> str:
    if asks_about_drug_label(state['question']):
        return 'dosage'
    if len(state['question'].split()) < 3 and not (state.get('active_note') or state.get('note_filter')):
        return 'clarify'
    return 'retrieve'


def route_node(state: AgentState) -> AgentState:
    """Gemini picks the route when llm allows it (fabricated notes and a key),
    otherwise local rules do. A dose recorded in a note is never looked up on
    a drug label, whichever one decided."""
    decision = llm.gemini_route(state['question'], state.get('earlier_questions')) or {}
    route = decision.get('route') or _local_route(state)
    if route == 'dosage' and not asks_about_drug_label(state['question']):
        route = 'retrieve'
    update = {'route': route}
    if route == 'dosage':
        # Only a known drug name goes to openFDA, never other question text.
        update['drug_name'] = first_drug(state['question']) or first_drug(decision.get('drug_name') or '')
    if route == 'clarify':
        update['clarification_question'] = decision.get('clarification_question') or TOO_SHORT_TEXT
    return update


def make_select_note_node(embedding_model, faiss_index, provenance, directory):
    def select_note_node(state: AgentState) -> AgentState:
        if state.get('note_filter'):
            other = None if state.get('note_confirmed') else directory.someone_else(state['question'], state['note_filter'])
            if other:
                return {'route': 'clarify', 'clarification_question': directory.ask(other), 'choices': other.candidates}
            return {'note_id': str(state['note_filter'])}
        choice = directory.choose(
            state['question'], lambda: score_notes(state['question'], embedding_model, faiss_index, provenance))
        if choice.note_id:
            return {'note_id': choice.note_id}
        if choice.problem == 'vague' and state.get('active_note'):
            return {'note_id': state['active_note']}
        return {'route': 'clarify', 'clarification_question': directory.ask(choice), 'choices': choice.candidates}
    return select_note_node


def make_retrieve_node(embedding_model, faiss_index, chunks, provenance, directory, short=None):
    def retrieve_node(state: AgentState) -> AgentState:
        # Retrieve each part of a two-part question on its own; cite the
        # union of their passages, best first, without repeats. A part asking
        # for a test the note never mentions has no evidence to retrieve.
        parts = decompose(state['question']) if config.ANSWER_MODE == 'hybrid' else [state['question']]
        note_text = directory.text.get(state['note_id'], '')
        parts, not_mentioned = without_missing_tests(parts, note_text)
        part_evidence = [
            (part, retrieve_chunks(part, embedding_model, faiss_index, chunks, provenance,
                                   k=config.DEFAULT_TOP_K, note_filter=state['note_id'], short=short))
            for part in parts
        ]
        merged = {}
        for _, part_chunks in part_evidence:
            for chunk in part_chunks:
                merged.setdefault(chunk['chunk_idx'], chunk)
        return {'not_mentioned': not_mentioned, 'part_evidence': part_evidence, 'retrieved_chunks': list(merged.values())}
    return retrieve_node


def dosage_node(state: AgentState) -> AgentState:
    """openFDA label text, shown as it is. No label means a fixed reply, never
    a generated one."""
    drug_name = state.get('drug_name')
    label = fda_label_tool(drug_name) if drug_name else None
    if label:
        return {'fda_result': label, 'tool_used': f"FDA Label Lookup: {label.get('drug_name')}"}
    return {'draft_answer': NO_LABEL_TEXT, 'tool_used': 'FDA label lookup: no label found'}


def about_node(state: AgentState) -> AgentState:
    return {'draft_answer': ABOUT_TEXT, 'tool_used': 'About this assistant'}


def clarify_node(state: AgentState) -> AgentState:
    return {'needs_clarification': True}


def make_generate_node(local_generator):
    def generate_node(state: AgentState) -> AgentState:
        passages = state.get('retrieved_chunks') or []
        tool_used = f'Retrieved {len(passages)} evidence passages'
        if not passages:
            return {'draft_answer': NOT_IN_NOTES_TEXT, 'tool_used': tool_used}
        if config.ANSWER_MODE == 'hybrid' and state.get('part_evidence'):
            answer, refused = hybrid_answer(state['part_evidence'], local_generator)
        else:
            top = passages[:config.GENERATION_TOP_K]
            refused = config.ANSWERABILITY_CHECK and not is_answerable(state['question'], top, local_generator)
            answer = None if refused else generate_answer(state['question'], top, local_generator)[0]
        return {'draft_answer': answer if answer and not refused else NOT_IN_NOTES_TEXT, 'tool_used': tool_used}
    return generate_node


# Evaluation hook (evals/run_generation_eval.py): each callable is notified
# after every faithfulness check as observer(question, draft, reflection,
# attempt), with copies of the values. Empty in normal operation, and nothing
# it does is written back into the agent state.
_reflection_observers = []


def reflect_node(state: AgentState) -> AgentState:
    """Local faithfulness check: the rules in agent/reflection.py, then
    agent/verifier.py on what they pass. A rejected draft gives way to the passage sentence that best answers the question, if one is
    close enough, and otherwise to a refusal in respond_node."""
    draft = state.get('draft_answer')
    passages = state.get('retrieved_chunks', [])
    reflection = local_reflect(draft, passages)
    if reflection['supported'] and passages:
        rejected = verifier.unsupported(claims_of(draft), [p['chunk_text'] for p in passages])
        reflection = {'supported': not rejected, 'unsupported_claims': rejected}
    for observer in _reflection_observers:
        observer(state['question'], draft,
                 {**reflection, 'unsupported_claims': list(reflection['unsupported_claims'])}, 1)
    if reflection['supported'] is False and state.get('part_evidence'):
        quote = quoted_answer(state['part_evidence'])
        if quote:
            return {'draft_answer': quote, 'reflection': {
                'supported': True, 'unsupported_claims': [], 'method': 'quoted from the note'}}
    return {'reflection': reflection}


def reflect_structure_node(state: AgentState) -> AgentState:
    """Optional note on structure from Gemini. It never changes the answer,
    and llm keeps it off unless the notes are fabricated."""
    result = llm.gemini_reflect_structure(state['question'], state.get('draft_answer') or '')
    if result is None:
        return {}
    return {'reflection': {**state['reflection'], 'structural_note': result.get('note'),
                           'well_formed': result.get('well_formed', True)}}


def respond_node(state: AgentState) -> AgentState:
    update = {'citations': [
        {
            'subject_id': c['subject_id'],
            'hadm_id': c['hadm_id'],
            'chunk_idx': c['chunk_idx'],
            'score': round(c['score'], 4),
            'chunk_text': c['chunk_text'],
        }
        for c in state.get('retrieved_chunks', [])
    ]}
    if state.get('needs_clarification'):
        update.update(final_answer=state['clarification_question'], tool_used='Clarification requested')
    elif state.get('fda_result'):
        update['final_answer'] = None  # UI renders the FDA card directly, not as chat prose
    elif (state.get('reflection') or {}).get('supported') is False:
        update['final_answer'] = REFUSAL_TEXT
    else:
        update['final_answer'] = ' '.join(filter(None, [state.get('draft_answer'), state.get('not_mentioned')]))
    return update


# --- Graph ---------------------------------------------------------------

def _after_reflection(state: AgentState) -> str:
    wanted = config.ENABLE_EXTERNAL_REFLECTION and state['reflection']['supported']
    return 'reflect_structure' if wanted else 'respond'


def build_graph(embedding_model, faiss_index, chunks, provenance, local_generator, short=None):
    llm.allow_for_corpus(provenance)
    directory = NoteDirectory(chunks + (short.chunks if short else []),
                              provenance + (short.provenance if short else []))
    graph = StateGraph(AgentState)
    graph.add_node('route', route_node)
    graph.add_node('select_note', make_select_note_node(embedding_model, faiss_index, provenance, directory))
    graph.add_node('retrieve', make_retrieve_node(embedding_model, faiss_index, chunks, provenance, directory, short))
    graph.add_node('dosage', dosage_node)
    graph.add_node('about', about_node)
    graph.add_node('clarify', clarify_node)
    graph.add_node('generate', make_generate_node(local_generator))
    graph.add_node('reflect', reflect_node)
    graph.add_node('reflect_structure', reflect_structure_node)
    graph.add_node('respond', respond_node)

    graph.set_entry_point('route')
    graph.add_conditional_edges('route', lambda state: state['route'], {
        'retrieve': 'select_note',
        'dosage': 'dosage',
        'clarify': 'clarify',
        'direct': 'about',
    })
    graph.add_conditional_edges('select_note', lambda state: state['route'], {
        'retrieve': 'retrieve',
        'clarify': 'clarify',
    })
    graph.add_edge('retrieve', 'generate')
    graph.add_edge('generate', 'reflect')
    graph.add_conditional_edges('reflect', _after_reflection, ['reflect_structure', 'respond'])
    graph.add_edge('reflect_structure', 'respond')
    for node in ('dosage', 'about', 'clarify'):
        graph.add_edge(node, 'respond')
    graph.add_edge('respond', END)
    return graph.compile()


_compiled_graph = None


def get_graph(embedding_model=None, faiss_index=None, chunks=None, provenance=None, local_generator=None,
              short=None):
    """Builds the compiled graph on first call and reuses it after. The
    dependencies are only required on the first (building) call -- later
    callers (e.g. Flask request handlers) can call get_graph() with no
    arguments once the app has initialized it once at startup."""
    global _compiled_graph
    if _compiled_graph is None:
        if embedding_model is None:
            raise RuntimeError(
                'get_graph() must be called once with embedding_model/faiss_index/'
                'chunks/provenance/local_generator (e.g. at app startup) before '
                'being called with no arguments.'
            )
        _compiled_graph = build_graph(embedding_model, faiss_index, chunks, provenance, local_generator, short)
    return _compiled_graph


# --- Conversations ---------------------------------------------------------

@dataclass
class Session:
    """What one conversation carries from turn to turn."""
    questions: list[str] = field(default_factory=list)
    note_id: str | None = None
    unanswered: str | None = None   # the question we answered with "which patient?"


_sessions: OrderedDict[str, Session] = OrderedDict()
_sessions_lock = threading.Lock()
_QUESTION_START = re.compile(
    r'(?:what|which|who|when|where|why|how|is|are|was|were|did|does|do|has|have|had|can|list|show|tell|give)\b',
    re.IGNORECASE)


def _session(thread_id):
    with _sessions_lock:
        session = _sessions.setdefault(thread_id, Session())
        _sessions.move_to_end(thread_id)
        while len(_sessions) > config.MAX_SESSIONS:
            _sessions.popitem(last=False)
        return session


def new_turn(question: str, session: Session | None = None, note_id: str | None = None,
             confirmed: bool = False) -> AgentState:
    session = session or Session()
    return {
        'question': question,
        'earlier_questions': session.questions[-3:],
        'active_note': session.note_id,
        'note_filter': note_id,
        'note_confirmed': confirmed,
        'needs_clarification': False,
        'retrieved_chunks': [],
    }


def run_turn(question: str, thread_id: str, note_id: str | None = None, confirmed: bool = False) -> AgentState:
    """One turn of a conversation. A reply such as "the 68 year old with
    pneumonia" to "which patient?" finishes the question that was waiting."""
    session = _session(thread_id)
    asked = question = spell_out(question)
    if session.unanswered and not _QUESTION_START.match(question.strip()) and '?' not in question:
        reply = re.sub(r'^\s*(?:for|about)\s+', '', question).strip(' .')
        if not re.search(r'\bpatient\b|\byears?[\s-]old\b|\d{6,}', reply, re.IGNORECASE):
            condition = re.sub(r'^(?:the|an?)\s+', '', reply, flags=re.IGNORECASE)
            reply = f'the {condition} patient'
        asked = f"{session.unanswered.rstrip(' ?.')} for {reply}?"
    state = get_graph().invoke(new_turn(asked, session, note_id, confirmed))

    session.questions = [*session.questions, question][-3:]
    session.note_id = state.get('note_id') or session.note_id
    waiting = state.get('needs_clarification') and state.get('clarification_question') != TOO_SHORT_TEXT
    session.unanswered = asked if waiting else None
    return state
