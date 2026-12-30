"""Drug names, question type, patient choice, short sections and rate limit."""
import numpy as np
import pytest

from core.drugs import find_drugs, ingredients
from core.notes import NoteDirectory
from core.extractive import admission_medications, hospital_course_first
from core.questions import asks_about_drug_label, missing_test, spell_out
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
    ('Did the furosemide dose change?', False),
    ('What is their dose of apixaban?', False),
])
def test_label_questions_and_recorded_doses(question, label):
    assert asks_about_drug_label(question) is label


@pytest.mark.parametrize('typed, read', [
    ('D/c dose of Lasix?', 'discharge dose of Lasix (furosemide)?'),
    ('Is she on Eliquis?', 'Is she on Eliquis (apixaban)?'),
    ('Any AC on board?', 'Any anticoagulation on board?'),
    ('68yo w/ PNA, d/c meds?', '68 year old with pneumonia, discharge medications?'),
    ("Why was Lasix d/c'd?", 'Why was Lasix (furosemide) stopped?'),
    ("When was the pt d/c'd?", 'When was the patient discharged?'),
    ('What was their long-term blood sugar?', 'What was their long-term blood sugar (hemoglobin A1c)?'),
])
def test_shorthand_and_everyday_names(typed, read):
    assert spell_out(typed) == read
    assert spell_out(read) == read


@pytest.mark.parametrize('typed', [
    'Take insulin AC meals', 'Is the AC joint tender?', 'Insulin AC?', 'PT started on day 1?', 'D/c furosemide?',
    'What medications did the patient go home on?', 'Did the MS get worse?',
])
def test_shorthand_with_several_meanings_is_left_alone(typed):
    assert spell_out(typed) == typed


def test_shorthand_never_turns_advice_into_a_record():
    assert not asks_about_drug_label(spell_out('D/c dose of Lasix?'))
    for question in ('What dose of Lasix should I give at d/c?', 'Usual dose of Lasix?', 'Max dose of abx?'):
        assert asks_about_drug_label(spell_out(question))


def test_named_test_missing_from_the_note():
    note = 'Hemoglobin 12.8, WBC 14.2, trop negative. CT head without bleed.'
    assert missing_test('What was the hemoglobin A1c?', note)
    assert missing_test('What did the MRI show?', note)
    assert not missing_test('What was the troponin?', note)      # "trop"
    assert not missing_test('What did the CT show?', note)
    assert not missing_test('Which cholesterol medications was the patient given?', note)
    assert not missing_test('What was the blood sugar?', note)   # not an exact name, so no opinion


def test_medications_come_from_the_right_time():
    home, course, before = ({'chunk_text': t} for t in (
        '[Discharge Medications] 1. Prednisone', '[Brief Hospital Course] Given albuterol.',
        '[Medications on Admission] Fluticasone.'))
    chunks = [home, before, course]
    assert hospital_course_first('Which drugs did the patient receive in hospital?', chunks) == [course]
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
    ('What was the 59 year old with a stroke given?', None, 'unknown'),   # the age alone is not enough
    ('What was the 59 year old given?', '1000001', None),
    ('Is the man with COPD a smoker?', '1000001', None),
    ('Compare the COPD patient and the heart failure patient', None, 'several'),
])
def test_choosing_a_patient(question, note, problem):
    choice = NOTES.choose(question, dict)
    assert (choice.note_id, choice.problem) == (note, problem)


def test_two_fitting_notes_need_a_clear_winner():
    question = 'What was the heart rate of the atrial fibrillation patient?'
    assert NOTES.choose(question, lambda: {'1000002': 0.60, '1000003': 0.50}).note_id == '1000002'
    assert NOTES.choose(question, lambda: {'1000002': 0.600, '1000003': 0.599}).problem == 'close'


def notes_like_mimic(n):
    chunks = [f'[History of Present Illness] A ___ year old with pneumonia{" and gout" * (i == 0)}.' for i in range(n)]
    return NoteDirectory(chunks, [{'subject_id': i, 'hadm_id': 1000 + i} for i in range(n)])


def test_patient_admitted_for_a_condition_comes_before_one_who_also_has_it():
    notes = NoteDirectory(
        ['[Discharge Diagnosis] Heart failure. Atrial fibrillation.', '[Discharge Diagnosis] New atrial fibrillation.'],
        [{'subject_id': 1, 'hadm_id': 1000001}, {'subject_id': 2, 'hadm_id': 1000002}])
    question = 'What was the atrial fibrillation patient given?'
    assert notes.choose(question, lambda: {'1000001': 0.9, '1000002': 0.1}).note_id == '1000002'


def test_similarity_never_picks_one_of_many():
    notes = notes_like_mimic(20)
    choice = notes.choose('What was the pneumonia patient given?', lambda: pytest.fail('guessed by similarity'))
    assert choice.problem == 'close' and '20 patients fit' in notes.ask(choice)
    assert notes.choose('What was the patient with pneumonia and gout given?', dict).note_id == '1000'


def test_blanked_out_ages_are_not_held_against_a_note():
    notes = notes_like_mimic(20)
    assert notes.choose('What was the 68 year old with pneumonia and gout given?', dict).note_id == '1000'
    vague = notes.choose('What was the 68 year old given?', dict)
    assert vague.problem == 'vague' and 'year old' not in notes.ask(vague)


def test_short_sections_round_trip(tmp_path):
    path = str(tmp_path / 'short.pkl')
    assert load(path, 10) is None   # an older index without the file still works
    save(path, ['[Allergies] None.'], [{'subject_id': 1, 'hadm_id': 7}], [[3.0, 4.0]])
    short = load(path, 10)
    (i, score), = short.candidates('7', np.array([0.6, 0.8], dtype='float32'))
    assert score == pytest.approx(1.0) and short.result(i, score)['chunk_idx'] == 10
    assert short.candidates('8', np.zeros(2)) == []


def test_blank_sections_are_left_out():
    pytest.importorskip('pandas')   # chunking belongs to the local pipeline
    from core.chunking import short_sections
    text = 'Allergies:\nNKDA\nFamily History:\n___\nSocial History:\n___.\nChief Complaint:\nCough\nChief Complaint:\nCough\n'
    assert short_sections(text) == ['[Allergies] NKDA', '[Chief Complaint] Cough']


def test_rate_limiter():
    now = [0.0]
    limiter = RateLimiter(2, 60, clock=lambda: now[0])
    assert [limiter.wait_seconds('a') for _ in range(3)] == [0, 0, 60]
    assert limiter.wait_seconds('b') == 0
    now[0] = 60.0
    assert limiter.wait_seconds('a') == 0
