import logging
import uuid

import pytest

import app as app_module
from evals import ui_summary
from evals.golden import GOLDEN_FILES, load_questions


@pytest.fixture
def flask_app(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module.config, 'OUTPUT_DIR', str(tmp_path))
    monkeypatch.setattr(app_module, 'SentenceTransformer', lambda _name: object())
    monkeypatch.setattr(app_module, 'load_index', lambda _path: (object(), [], []))
    monkeypatch.setattr(app_module, 'load_generator', lambda: object())
    monkeypatch.setattr(app_module, 'get_graph', lambda *_args: object())
    monkeypatch.setattr(app_module, 'run_turn', lambda *_args, **_kwargs: _result())

    application = app_module.create_app()
    application.config.update(
        TESTING=True,
        SECRET_KEY='test-secret',
        PROPAGATE_EXCEPTIONS=False,
    )
    return application


def _result(**overrides):
    result = {
        'final_answer': 'Grounded answer.',
        'route': 'retrieve',
        'tool_used': 'Retrieved 1 evidence passages',
        'citations': [{'chunk_text': 'Evidence.', 'chunk_idx': 0, 'score': 0.91}],
        'reflection': {'supported': True, 'unsupported_claims': []},
        'needs_clarification': False,
        'fda_result': None,
    }
    result.update(overrides)
    return result


def test_get_index_passes_non_sensitive_metadata_and_security_headers(
        flask_app, monkeypatch):
    captured = {}

    def fake_render(template_name, **context):
        captured['template_name'] = template_name
        captured['context'] = context
        return 'index'

    monkeypatch.setattr(app_module, 'render_template', fake_render)
    monkeypatch.setattr(ui_summary, 'load_summary', lambda path: {'summary_path': path})

    response = flask_app.test_client().get('/evidence')

    assert response.status_code == 200
    assert response.get_data(as_text=True) == 'index'
    assert captured == {
        'template_name': 'evidence.html',
        'context': {
            'accuracy_pct': None,
            'accuracy_label': None,
            'dataset_version': 'MIMIC-IV-Note v2.2',
            'generator_model': app_module.config.LOCAL_GENERATOR_MODEL,
            'public_demo': False,
            'gemini_enabled': bool(app_module.config.GEMINI_API_KEY),
            'eval_demo': {'summary_path': ui_summary.DEMO_SUMMARY},
            'eval_real': {'summary_path': ui_summary.REAL_SUMMARY},
        },
    }
    assert response.headers['Content-Security-Policy'] == (
        "default-src 'self'; base-uri 'self'; object-src 'none'; "
        "frame-ancestors 'none'; form-action 'self'; connect-src 'self'; "
        "img-src 'self'; font-src 'self'; script-src 'self'; style-src 'self'"
    )
    assert response.headers['X-Content-Type-Options'] == 'nosniff'
    assert response.headers['X-Frame-Options'] == 'DENY'
    assert response.headers['Referrer-Policy'] == 'no-referrer'
    assert response.headers['Cache-Control'] == 'no-store'


@pytest.mark.parametrize(
    'result',
    [
        _result(),
        _result(
            final_answer='Which admission should I review?',
            route='clarify',
            tool_used='Clarification requested',
            citations=[],
            reflection=None,
            needs_clarification=True,
        ),
        _result(
            final_answer=None,
            route='dosage',
            tool_used='FDA Label Lookup: metformin',
            citations=[],
            reflection=None,
            fda_result={
                'drug_name': 'metformin',
                'dosage_and_administration': 'Use as directed.',
            },
        ),
    ],
    ids=['retrieval', 'clarification', 'fda'],
)
def test_ask_preserves_success_contract_across_branches(
        flask_app, monkeypatch, result):
    monkeypatch.setattr(app_module, 'run_turn', lambda *_args, **_kwargs: result)

    response = flask_app.test_client().post('/ask', json={'question': 'Question?'})

    assert response.status_code == 200
    assert response.get_json() == {
        'answer': result['final_answer'],
        'route': result['route'],
        'tool_used': result['tool_used'],
        'citations': result['citations'],
        'reflection': result['reflection'],
        'needs_clarification': result['needs_clarification'],
        'fda_result': result['fda_result'],
        'note_id': None,
        'degraded': False,
        'evidence': app_module.trace(result['final_answer'], result['citations']) if result['citations'] else [],
        'kind': 'which' if result['needs_clarification'] else 'label' if result['fda_result'] else 'answer',
        'quoted': [],
        'choices': [],
    }


@pytest.mark.parametrize('question', [None, '', '   ', 42, []])
def test_ask_rejects_empty_or_non_string_questions(
        flask_app, monkeypatch, question):
    called = False

    def fake_run_turn(*_args, **_kwargs):
        nonlocal called
        called = True
        return _result()

    monkeypatch.setattr(app_module, 'run_turn', fake_run_turn)

    response = flask_app.test_client().post('/ask', json={'question': question})

    assert response.status_code == 400
    assert response.get_json() == {
        'error': {
            'code': 'INVALID_QUESTION',
            'message': app_module.ERROR_MESSAGES['INVALID_QUESTION'],
        }
    }
    assert called is False


@pytest.mark.parametrize(
    'request_kwargs',
    [
        {},
        {'data': '{broken', 'content_type': 'application/json'},
        {'json': []},
        {'json': None},
    ],
    ids=['missing', 'malformed', 'array', 'null'],
)
def test_ask_rejects_missing_or_malformed_json(flask_app, request_kwargs):
    response = flask_app.test_client().post('/ask', **request_kwargs)

    assert response.status_code == 400
    assert response.get_json()['error']['code'] == 'REQUEST_FAILED'


@pytest.mark.parametrize('thread_id', [None, '', 'not-a-uuid', 123, []])
def test_ask_rejects_invalid_client_thread_ids(
        flask_app, monkeypatch, thread_id):
    called = False

    def fake_run_turn(*_args, **_kwargs):
        nonlocal called
        called = True
        return _result()

    monkeypatch.setattr(app_module, 'run_turn', fake_run_turn)

    response = flask_app.test_client().post(
        '/ask', json={'question': 'Question?', 'thread_id': thread_id})

    assert response.status_code == 400
    assert response.get_json()['error']['code'] == 'REQUEST_FAILED'
    assert called is False


def test_client_thread_ids_are_namespaced_and_isolate_tabs(
        flask_app, monkeypatch):
    thread_ids = []

    def fake_run_turn(_question, thread_id):
        thread_ids.append(thread_id)
        return _result()

    monkeypatch.setattr(app_module, 'run_turn', fake_run_turn)
    client = flask_app.test_client()
    first_tab = str(uuid.uuid4())
    second_tab = str(uuid.uuid4())

    for tab_id in (first_tab, second_tab, first_tab):
        response = client.post(
            '/ask', json={'question': 'Question?', 'thread_id': tab_id})
        assert response.status_code == 200

    with client.session_transaction() as browser_session:
        session_id = browser_session['session_id']

    assert thread_ids == [
        f'{session_id}:{first_tab}',
        f'{session_id}:{second_tab}',
        f'{session_id}:{first_tab}',
    ]
    assert thread_ids[0] != thread_ids[1]


def test_same_client_thread_id_is_isolated_between_browser_sessions(
        flask_app, monkeypatch):
    thread_ids = []

    def fake_run_turn(_question, thread_id):
        thread_ids.append(thread_id)
        return _result()

    monkeypatch.setattr(app_module, 'run_turn', fake_run_turn)
    tab_id = str(uuid.uuid4())

    for client in (flask_app.test_client(), flask_app.test_client()):
        response = client.post(
            '/ask', json={'question': 'Question?', 'thread_id': tab_id})
        assert response.status_code == 200

    assert thread_ids[0].endswith(f':{tab_id}')
    assert thread_ids[1].endswith(f':{tab_id}')
    assert thread_ids[0] != thread_ids[1]


def test_legacy_ask_uses_session_only_thread_id(flask_app, monkeypatch):
    observed = {}

    def fake_run_turn(question, thread_id):
        observed.update(question=question, thread_id=thread_id)
        return _result()

    monkeypatch.setattr(app_module, 'run_turn', fake_run_turn)
    client = flask_app.test_client()

    response = client.post('/ask', json={'question': '  Question?  '})

    with client.session_transaction() as browser_session:
        session_id = browser_session['session_id']
    assert response.status_code == 200
    assert observed == {'question': 'Question?', 'thread_id': session_id}


def test_operational_failure_is_logged_and_sanitized(
        flask_app, monkeypatch, caplog):
    secret = 'private exception detail'

    def fail_run_turn(*_args, **_kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr(app_module, 'run_turn', fail_run_turn)

    with caplog.at_level(logging.ERROR):
        response = flask_app.test_client().post(
            '/ask', json={'question': 'Question?'})

    assert response.status_code == 500
    assert response.get_json() == {
        'error': {
            'code': 'REQUEST_FAILED',
            'message': app_module.ERROR_MESSAGES['REQUEST_FAILED'],
        }
    }
    assert secret not in response.get_data(as_text=True)
    assert 'Clinical request failed' in caplog.text


def test_unexpected_failure_uses_internal_error_fallback(
        flask_app, monkeypatch, caplog):
    secret = 'private framework detail'

    def fail_render(*_args, **_kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr(app_module, 'render_template', fail_render)

    with caplog.at_level(logging.ERROR):
        response = flask_app.test_client().get('/')

    assert response.status_code == 500
    assert response.get_json() == {
        'error': {
            'code': 'INTERNAL_ERROR',
            'message': app_module.ERROR_MESSAGES['INTERNAL_ERROR'],
        }
    }
    assert secret not in response.get_data(as_text=True)
    assert 'Unhandled application error' in caplog.text


def test_generate_node_reports_retrieved_evidence_passages(monkeypatch):
    graph_module = pytest.importorskip('agent.graph')
    monkeypatch.setattr(
        graph_module,
        'generate_answer',
        lambda _question, _chunks, _generator: ('Grounded answer.', 0.1),
    )
    state = {
        'question': 'Question?',
        'step_count': 0,
        'fda_result': None,
        'retrieved_chunks': [
            {'chunk_text': 'First passage.'},
            {'chunk_text': 'Second passage.'},
        ],
    }

    result = graph_module.make_generate_node(object())(state)

    assert result['tool_used'] == 'Retrieved 2 evidence passages'


def test_module_level_vercel_app_is_fabricated_and_healthy():
    application = app_module.app
    assert application.config['PUBLIC_DEMO'] is True

    response = application.test_client().get('/healthz')

    assert response.status_code == 200
    body = response.get_json()
    assert body['status'] == 'ok'
    assert body['runtime'] == 'synthetic-demo'
    assert body['data_boundary'] == 'fabricated-only'
    # The public runtime now retrieves and generates via the Gemini API (see
    # demo/runtime.py), falling back to an offline method only if no key is
    # configured or a call fails -- so this reflects whether a key is set,
    # not a hardcoded False.
    assert body['external_ai'] == bool(app_module.config.GEMINI_API_KEY)


def test_public_demo_question_returns_only_synthetic_evidence(monkeypatch):
    import demo.runtime
    monkeypatch.setattr(demo.runtime, 'get_client', lambda: None)
    response = app_module.app.test_client().post(
        '/ask',
        json={'question': 'What was the discharge diagnosis of the pneumonia patient?'},
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload['route'] == 'retrieve'
    assert payload['degraded'] is True and payload['reflection'] is None
    assert payload['citations']
    assert all(item['subject_id'] >= 9_000_000 for item in payload['citations'])
    assert all(item['hadm_id'] >= 29_000_000 for item in payload['citations'])


def test_public_runtime_never_reads_the_real_summary(monkeypatch):
    requested = []
    monkeypatch.setattr(ui_summary, 'load_summary', lambda path: requested.append(path))
    captured = {}
    monkeypatch.setattr(app_module, 'render_template', lambda name, **ctx: captured.update(ctx) or 'index')

    assert app_module.app.test_client().get('/evidence').status_code == 200
    assert requested == [ui_summary.DEMO_SUMMARY]
    assert captured['eval_real'] is None


def test_rendered_page_contains_no_golden_question_text():
    page = app_module.app.test_client().get('/evidence').get_data(as_text=True)
    assert 'Golden question set' in page
    for question in load_questions(GOLDEN_FILES['demo']):
        assert question['question'] not in page


def test_oversized_request_is_refused_before_parsing():
    response = app_module.app.test_client().post('/ask', data=b'x' * 100_000, content_type='application/json')
    assert response.status_code == 413
    assert response.get_json()['error']['code'] == 'INVALID_QUESTION'


def test_public_app_limits_how_often_one_address_asks(monkeypatch):
    monkeypatch.setattr(app_module.config, 'PUBLIC_RATE_LIMIT', 2)
    client = app_module.create_app(app_module.PUBLIC_RUNTIME).test_client()
    ask = lambda ip: client.post('/ask', json={'question': 'Labs'}, headers={'x-real-ip': ip})
    assert [ask('1.1.1.1').status_code for _ in range(3)] == [200, 200, 429]
    assert int(ask('1.1.1.1').headers['Retry-After']) > 0
    assert ask('2.2.2.2').status_code == 200


def test_placeholder_secret_only_allowed_on_this_machine(monkeypatch):
    monkeypatch.setattr(app_module.config, 'FLASK_SECRET_KEY', 'change-me-generate-a-random-value')
    monkeypatch.setattr(app_module.config, 'FLASK_HOST', '127.0.0.1')
    app_module._check_secret_key('local')
    monkeypatch.setattr(app_module.config, 'FLASK_HOST', '0.0.0.0')
    with pytest.raises(SystemExit):
        app_module._check_secret_key('local')


def test_folders_and_notes_of_the_public_demo():
    client = app_module.app.test_client()
    listed = client.get('/notes').get_json()
    assert listed['by_id_only'] is False and len(listed['folders']) == 10
    assert {'note_id': '29000002', 'label': 'Heart failure', 'age': 74} in listed['folders']
    note = client.get('/notes/29000002').get_json()
    assert [s['section'] for s in note['sections']] == app_module.config.MIMIC_SECTIONS
    assert client.get('/notes/123').status_code == 404


def test_evidence_positions_fit_the_note_that_is_shown(monkeypatch):
    import demo.runtime
    monkeypatch.setattr(demo.runtime, 'get_client', lambda: object())
    monkeypatch.setattr(demo.runtime, '_semantic_scores', lambda _c, questions, _d: [demo.runtime._keyword_scores(q) for q in questions])
    monkeypatch.setattr(demo.runtime, '_generate_with_gemini', lambda *_a, **_k: 'Furosemide 60 mg PO daily was prescribed.')
    client = app_module.app.test_client()
    answer = client.post('/ask', json={'question': 'What dose of furosemide was prescribed?', 'note_id': 29000002}).get_json()
    sections = {s['chunk_idx']: s for s in client.get('/notes/29000002').get_json()['sections']}
    marked = [sections[m['chunk_idx']]['text'][m['start'] - sections[m['chunk_idx']]['offset']:m['end'] - sections[m['chunk_idx']]['offset']]
              for e in answer['evidence'] for m in e['marks']]
    assert '1. Furosemide 60 mg PO daily' in marked


def test_real_notes_are_not_listed_and_open_on_this_machine_only(flask_app, monkeypatch):
    from core.note_view import NoteView
    real = NoteView([{'hadm_id': 20000001, 'chunk_idx': 0, 'chunk_text': '[Allergies] NKDA'}])
    monkeypatch.setattr(app_module, 'load_index', lambda _path: (
        object(), ['[Allergies] NKDA'], [{'subject_id': 1, 'hadm_id': 20000001}]))
    client = app_module.create_app().test_client()
    assert real.folders() == [] and client.get('/notes').get_json() == {'folders': [], 'by_id_only': True}
    assert client.get('/notes/20000001').get_json()['sections'][0]['text'] == 'NKDA'
    assert client.get('/notes/20000001', environ_base={'REMOTE_ADDR': '192.168.1.9'}).status_code == 404


def _ask(question, **body):
    return app_module.app.test_client().post('/ask', json={'question': question, **body}).get_json()


def test_kinds_of_reply_and_folders_to_choose_from(monkeypatch):
    import demo.runtime
    monkeypatch.setattr(demo.runtime, 'get_client', lambda: None)
    vague = _ask('What medications did the patient go home on?')
    assert (vague['kind'], vague['choices']) == ('which', [])
    two = _ask('Do the 81 year old and the 84 year old have allergies?')
    assert (two['kind'], two['choices']) == ('which', ['29000003', '29000004'])
    quote = _ask('What is the discharge diagnosis?', note_id=29000003)
    assert quote['kind'] == 'quote' and quote['degraded'] and quote['evidence'] == []
    sections = app_module.app.test_client().get('/notes/29000003').get_json()['sections']
    assert [s['section'] for s in sections if s['chunk_idx'] in quote['quoted']] == ['Discharge Diagnosis']
    assert _ask('What was the troponin?', note_id=29000003)['kind'] == 'missing'


def test_an_open_folder_never_answers_about_someone_else(monkeypatch):
    import demo.runtime
    monkeypatch.setattr(demo.runtime, 'get_client', lambda: None)
    question = 'What allergies does the 81 year old with the hip fracture have?'
    other = _ask(question, note_id=29000002)
    assert (other['kind'], other['choices']) == ('which', ['29000003'])
    assert _ask(question, note_id=29000003)['note_id'] == '29000003'
    assert _ask(question, note_id=29000002, confirmed=True)['note_id'] == '29000002'
    assert _ask('What allergies does the patient have?', note_id=29000002)['note_id'] == '29000002'
    assert _ask('What allergies does the heart failure patient have?', note_id=29000002)['note_id'] == '29000002'


def test_suggested_questions_are_answered_by_their_own_note(monkeypatch):
    import demo.runtime
    from demo.notes import DEMO_NOTES, SUGGESTED
    monkeypatch.setattr(demo.runtime, 'get_client', lambda: None)
    text = {n['hadm_id']: ' '.join(n['text'].split()) for n in DEMO_NOTES}
    assert set(SUGGESTED) == set(text)
    for note_id, questions in SUGGESTED.items():
        assert len(questions) == 3
        for question, answer in questions:
            assert answer in text[note_id], question
            reply = demo.runtime.run_turn(question, note_id=str(note_id))
            assert app_module.answer_kind(reply) == 'quote', question   # no Gemini here, but the note was searched


def test_real_admissions_are_never_offered_as_choices(flask_app, monkeypatch):
    monkeypatch.setattr(app_module, 'run_turn', lambda *_a, **_k: _result(
        needs_clarification=True, route='clarify', choices=['20000001']))
    assert flask_app.test_client().post('/ask', json={'question': 'Who?'}).get_json()['choices'] == []
