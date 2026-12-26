import numpy as np
import pytest

import demo.runtime as demo_runtime
from demo.runtime import PUBLIC_DATASET_LABEL, run_turn


@pytest.fixture(autouse=False)
def force_offline(monkeypatch):
    """Forces the offline keyword-matching path regardless of whether a real
    GEMINI_API_KEY is present in the environment running the tests, so these
    tests are deterministic and don't depend on network access."""
    monkeypatch.setattr(demo_runtime, 'get_client', lambda: None)


def test_public_label_is_explicitly_fabricated():
    assert 'Synthetic' in PUBLIC_DATASET_LABEL
    assert 'no patient data' in PUBLIC_DATASET_LABEL


def test_diagnosis_query_is_grounded_in_fabricated_evidence(force_offline):
    result = run_turn('What was the discharge diagnosis of the pneumonia patient?')

    assert result['route'] == 'retrieve'
    assert result['reflection'] is None and 'closest passage' in result['final_answer']
    assert result['citations']
    assert 'fabricated demo record' in result['final_answer']
    assert all(citation['subject_id'] >= 9_000_000 for citation in result['citations'])


def test_public_runtime_refuses_dosing_advice_without_network_lookup():
    # The dosing-advice safety check runs before any client/Gemini lookup,
    # so this holds regardless of whether a key is configured.
    result = run_turn('What dose should I prescribe?')

    assert result['route'] == 'direct'
    assert result['citations'] == []
    assert 'does not provide prescribing or dosing advice' in result['final_answer']


def test_medication_question_does_not_collide_with_disposition(force_offline):
    # Regression test: "home" used to be a standalone trigger word for the
    # Discharge Disposition section, so a medications question containing
    # "at home" incorrectly matched disposition instead. See README's
    # Public deployment (Vercel) section for the full writeup.
    result = run_turn('What was the pneumonia patient prescribed to take at home?')

    assert result['citations']
    assert ', Discharge Medications:' in result['final_answer']


class _FakeEmbedding:
    def __init__(self, values):
        self.values = values


class _FakeEmbedResponse:
    def __init__(self, vectors):
        self.embeddings = [_FakeEmbedding(v) for v in vectors]


class _FakeGenerateResponse:
    def __init__(self, text):
        self.text = text


class _FakeClient:
    """Stands in for google.genai.Client so the Gemini-backed path can be
    tested without a real network call. embed_content returns a fixed
    all-ones vector regardless of input (cosine similarity then ranks purely
    by the header-boost term, which is enough to test the wiring)."""

    def __init__(self, generate_text):
        self._generate_text = generate_text
        self.models = self

    def embed_content(self, model, contents, config):
        dim = 3072
        return _FakeEmbedResponse([[1.0] * dim for _ in contents])

    def generate_content(self, model, contents, config):
        return _FakeGenerateResponse(self._generate_text)


def test_gemini_path_used_when_client_available(monkeypatch):
    fake_answer = (
        'The documented discharge diagnosis is community acquired pneumonia, '
        'right lower lobe, with type 2 diabetes mellitus and hyperglycemia.'
    )
    monkeypatch.setattr(demo_runtime, 'get_client', lambda: _FakeClient(fake_answer))

    result = run_turn('What is the discharge diagnosis of the pneumonia patient?')

    assert 'Gemini' in result['tool_used']
    assert result['final_answer'] == fake_answer
    assert result['citations']


def test_falls_back_to_offline_path_when_gemini_call_raises(monkeypatch):
    class _BrokenClient:
        class models:
            @staticmethod
            def embed_content(*args, **kwargs):
                raise RuntimeError('simulated network failure')

    monkeypatch.setattr(demo_runtime, 'get_client', lambda: _BrokenClient())

    result = run_turn('What is the discharge diagnosis of the pneumonia patient?')

    assert 'offline' in result['tool_used']
    assert result['citations']


def test_question_naming_nobody_asks_which_patient(force_offline):
    for question in ('What medications were prescribed at discharge?', 'What was the potassium?',
                     'What medications was the stroke patient discharged on?',
                     'What medications were the pneumonia patient and the asthma patient discharged on?'):
        result = run_turn(question)
        assert result['needs_clarification'] and not result['citations'], question


def test_every_passage_comes_from_the_patient_asked_about(force_offline):
    result = run_turn('What was the heart failure patient discharged on?')
    assert {c['hadm_id'] for c in result['citations']} == {29000002}
    assert result['note_id'] == '29000002' and result['degraded'] is True


def test_recorded_dose_is_answered_and_general_dose_is_not(force_offline):
    recorded = run_turn('What dose of furosemide was the heart failure patient discharged on?')
    assert 'Furosemide 60 mg' in recorded['final_answer']
    assert run_turn('What is the usual dose of furosemide?')['route'] == 'direct'


def test_short_sections_can_be_quoted(force_offline):
    result = run_turn('What is the family history of the 45 year old with new diabetes?')
    assert 'Both parents with type 2 diabetes' in result['final_answer']


def test_rejected_draft_is_replaced_by_a_quote(monkeypatch):
    monkeypatch.setattr(demo_runtime, 'get_client', lambda: _FakeClient('The patient was discharged on warfarin.'))
    result = run_turn('What medications was the pneumonia patient discharged on?')
    assert 'warfarin' not in result['final_answer'] and 'Levofloxacin 750 mg' in result['final_answer']
    assert result['degraded'] is False


def test_missing_test_is_refused_without_generating(force_offline):
    result = run_turn('What was the hemoglobin A1c of the pneumonia patient?')
    assert result['final_answer'] == demo_runtime.NOT_IN_NOTES_TEXT and not result['citations']


def test_missing_half_is_said_and_the_other_half_answered(monkeypatch):
    client, asked = _FakeClient('The patient had pneumonia.'), []
    generate = client.generate_content
    client.generate_content = lambda **kw: asked.append(kw['contents']) or generate(**kw)
    monkeypatch.setattr(demo_runtime, 'get_client', lambda: client)
    result = run_turn('What was the hemoglobin A1c of the pneumonia patient, and what was the sodium?')
    assert result['final_answer'].startswith('The patient had pneumonia.')
    assert 'does not mention this' in result['final_answer'] and 'A1c' in result['final_answer']
    assert 'A1c' not in asked[0].split('Question:')[1]


def test_both_halves_of_a_question_are_retrieved(force_offline):
    result = run_turn('What is the drug allergy of the pneumonia patient, and what follow-up was arranged?')
    sections = {c['chunk_text'].split(']')[0] for c in result['citations']}
    assert {'[Allergies', '[Followup Instructions'} <= sections


def test_no_gemini_call_starts_without_enough_time(monkeypatch):
    client = _FakeClient('unused')
    client.embed_content = client.generate_content = lambda **_: pytest.fail('called Gemini')
    monkeypatch.setattr(demo_runtime, 'get_client', lambda: client)
    monkeypatch.setattr(demo_runtime.config, 'PUBLIC_REQUEST_SECONDS', 5)
    assert run_turn('What medications was the pneumonia patient discharged on?')['degraded'] is True


def test_gemini_failure_is_logged_without_the_question(monkeypatch, caplog):
    class Broken:
        class models:
            @staticmethod
            def embed_content(**_):
                raise RuntimeError('pneumonia patient')
    monkeypatch.setattr(demo_runtime, 'get_client', lambda: Broken())
    run_turn('What medications was the pneumonia patient discharged on?')
    assert 'RuntimeError' in caplog.text and 'pneumonia' not in caplog.text


def test_visitors_during_a_cold_start_wait_for_the_connection(monkeypatch):
    """They used to be told there was no Gemini at all."""
    import time
    from concurrent.futures import ThreadPoolExecutor
    made = []

    def slow_client(api_key):
        time.sleep(0.05)
        made.append(object())
        return made[-1]

    monkeypatch.setattr(demo_runtime.genai, 'Client', slow_client)
    monkeypatch.setattr(demo_runtime.config, 'GEMINI_API_KEY', 'test')
    monkeypatch.setattr(demo_runtime, '_client', None)
    monkeypatch.setattr(demo_runtime, '_client_checked', False)
    with ThreadPoolExecutor(4) as pool:
        clients = list(pool.map(lambda _: demo_runtime.get_client(), range(4)))
    assert len(made) == 1 and set(clients) == set(made)
