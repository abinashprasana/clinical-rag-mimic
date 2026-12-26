"""The landing page shows recorded output. These fail when the recording no
longer matches the code or the notes. Re-record: python -m demo.build_showcase"""
import json

import pytest

import app as app_module
from core.note_view import NoteView
from demo import build_showcase, runtime
from demo.notes import DEMO_NOTES


@pytest.fixture(scope='module')
def show():
    return app_module.load_showcase()


def test_recorded_checker_verdicts_match_the_rules(show):
    assert json.loads(json.dumps(build_showcase.checker(NoteView(runtime.passages())))) == show['checker']


def test_highlighted_words_are_in_that_patients_note(show):
    notes = {str(n['hadm_id']): ' '.join(n['text'].split()) for n in DEMO_NOTES}
    for answer in show['answers']:
        for text, marked in answer['found']['parts']:
            assert not marked or ' '.join(text.split()) in notes[answer['note_id']]
    for folder in show['folders']:
        assert ' '.join(folder['medications'].split()) in notes[folder['note_id']]


def test_refused_question_really_has_no_answer(show):
    refused = [a for a in show['answers'] if a.get('refused')]
    assert len(refused) == 1
    assert not any('ferritin' in n['text'].lower() for n in DEMO_NOTES if str(n['hadm_id']) == refused[0]['note_id'])


def test_vague_question_still_asks_which_patient(show):
    assert runtime.run_turn(show['vague']['question'])['final_answer'] == show['vague']['answer']


def test_landing_page_states_what_was_recorded():
    page = app_module.create_app(app_module.PUBLIC_RUNTIME).test_client().get('/')
    text = page.get_data(as_text=True)
    assert page.status_code == 200
    # The two misses are written out by hand in the template.
    wrong = [r['question'] for r in app_module.load_showcase()['results'] if not r['right']]
    assert len(wrong) == 2 and all(text.count(q) >= 2 for q in wrong)
    assert '<style' not in text and ' style=' not in text   # the CSP would block them
