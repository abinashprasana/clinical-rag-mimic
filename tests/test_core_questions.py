"""Drug names, question type, patient choice, short sections and rate limit."""
import numpy as np
import pytest

from core.drugs import find_drugs, ingredients
from core.notes import NoteDirectory
from core.extractive import admission_medications, hospital_course_first
from core.questions import asks_about_drug_label, missing_test
from core.rate_limit import RateLimiter
from core.short_sections import load, save


def test_drug_names():
    assert list(find_drugs('Insulin glargine 20 units, then Lasix.')) == ['insulin glargine', 'lasix']
    assert ingredients('Eliquis and apixaban') == {'apixaban'}
    assert not find_drugs('Sodium 136, glucose 210, potassium 4.0 and no alcohol use. Today the patient is stable.')


@pytest.mark.parametrize('question, label', [
    ('What is the usual dose of apixaban?', True),
    ('What are the contraindications for metformin?', True),
    ('What dosage of levofloxacin is recommended for community acquired pneumonia?', True),
    ('How much ibuprofen is safe?', True),
    ('What dose should I prescribe?', True),
    ('What dose of furosemide was the heart failure patient discharged on?', False),
    ('What dose of metoprolol was prescribed?', False),
    ('How much weight was lost during the admission?', False),
    ('What was the potassium?', False),
])
def test_label_questions_and_recorded_doses(question, label):
    assert asks_about_drug_label(question) is label


def test_named_test_missing_from_the_note():
    note = 'Hemoglobin 12.8, WBC 14.2, trop negative. CT head without bleed.'
    assert missing_test('What was the hemoglobin A1c?', note)
    assert missing_test('What did the MRI show?', note)
    assert not missing_test('What was the troponin?', note)      # "trop"
    assert not missing_test('What did the CT show?', note)
    assert not missing_test('What was the blood sugar?', note)   # not an exact name, so no opinion


def test_medications_come_from_the_right_time():
    home, course, before = ({'chunk_text': t} for t in (
        '[Discharge Medications] 1. Prednisone', '[Brief Hospital Course] Given albuterol.',
        '[Medications on Admission] Fluticasone.'))
    chunks = [home, before, course]
    assert hospital_course_first('Which drugs did the patient receive in hospital?', chunks)[0] is course
    assert hospital_course_first('Which drugs was the patient sent home on?', chunks) == chunks
    assert admission_medications('What was the patient taking before admission?', chunks) is before
    assert admission_medications('What was the patient discharged on?', chunks) is None


NOTES = NoteDirectory(
    ['[History of Present Illness] A 59 year old with chronic obstructive pulmonary disease and wheezing.',
     '[Chief Complaint] Wheezing, concerning for a COPD exacerbation.',
     '[History of Present Illness] A 71 year old with palpitations, found to be in atrial fibrillation.',
     '[Discharge Instructions] Take your blood thinner to reduce stroke risk.',
     '[Past Medical History] Heart failure, atrial fibrillation.'],
    [{'subject_id': s, 'hadm_id': h} for s, h in [(1, 1000001), (1, 1000001), (2, 1000002), (2, 1000002), (2000003, 1000003)]])


@pytest.mark.parametrize('question, note, problem', [
    ('What was the COPD patient given?', '1000001', None),
    ('What likely triggered the COPD exacerbation?', '1000001', None),
    ('Where did the 71 year old go?', '1000002', None),
    ('What happened in admission 1000003?', '1000003', None),
    ('What happened to 2000003?', '1000003', None),
    ('How much weight gain in a day should prompt the heart failure patient to call?', '1000003', None),
    ('What medications were prescribed at discharge?', None, 'vague'),
    ('Did the patient have chest pain?', None, 'vague'),
    ('What was the stroke patient discharged on?', None, 'unknown'),     # only "stroke risk" in a plan
    ('What was the diagnosis of the 33 year old?', None, 'unknown'),
    ('What happened in admission 9999999?', None, 'unknown'),
    ('Compare the COPD patient and the heart failure patient', None, 'several'),
])
def test_choosing_a_patient(question, note, problem):
    choice = NOTES.choose(question, dict)
    assert (choice.note_id, choice.problem) == (note, problem)


def test_two_fitting_notes_need_a_clear_winner():
    question = 'What was the heart rate of the atrial fibrillation patient?'
    assert NOTES.choose(question, lambda: {'1000002': 0.60, '1000003': 0.50}).note_id == '1000002'
    assert NOTES.choose(question, lambda: {'1000002': 0.600, '1000003': 0.599}).problem == 'close'


def test_short_sections_round_trip(tmp_path):
    path = str(tmp_path / 'short.pkl')
    assert load(path, 10) is None   # an older index without the file still works
    save(path, ['[Allergies] None.'], [{'subject_id': 1, 'hadm_id': 7}], [[3.0, 4.0]])
    short = load(path, 10)
    (i, score), = short.candidates('7', np.array([0.6, 0.8], dtype='float32'))
    assert score == pytest.approx(1.0) and short.result(i, score)['chunk_idx'] == 10
    assert short.candidates('8', np.zeros(2)) == []


def test_rate_limiter():
    now = [0.0]
    limiter = RateLimiter(2, 60, clock=lambda: now[0])
    assert [limiter.wait_seconds('a') for _ in range(3)] == [0, 0, 60]
    assert limiter.wait_seconds('b') == 0
    now[0] = 60.0
    assert limiter.wait_seconds('a') == 0
