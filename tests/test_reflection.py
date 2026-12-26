"""Adversarial unit tests for agent/reflection.py's local faithfulness
check -- feeds it a fabricated claim not present in the retrieved chunks
and asserts it's caught, per the reflection research implemented here
(a dedicated grounding check should catch unsupported claims rather than
silently returning them)."""
from agent.reflection import local_reflect

CHUNKS = [
    {'chunk_text': 'Patient was discharged home in stable condition with a '
                    'diagnosis of community acquired pneumonia. Discharge '
                    'medications include azithromycin 250 mg daily.'}
]


def test_supported_claim_passes():
    answer = 'The discharge diagnosis was community acquired pneumonia.'
    result = local_reflect(answer, CHUNKS)
    assert result['supported'] is True
    assert result['unsupported_claims'] == []


def test_fabricated_numeric_claim_is_caught():
    # 500 mg never appears in the retrieved chunk (only 250 mg does) --
    # a fabricated dose is exactly the highest-stakes failure mode.
    answer = 'The patient was prescribed azithromycin 500 mg daily.'
    result = local_reflect(answer, CHUNKS)
    assert result['supported'] is False
    assert result['unsupported_claims']


def test_fabricated_unrelated_claim_is_caught():
    answer = 'The patient underwent emergency cardiac bypass surgery.'
    result = local_reflect(answer, CHUNKS)
    assert result['supported'] is False


def test_explicit_refusal_is_always_supported():
    answer = 'I cannot find this information in the provided notes.'
    result = local_reflect(answer, CHUNKS)
    assert result['supported'] is True


def test_nothing_to_check_is_not_reported_as_supported():
    assert local_reflect('Take 5000 mg hourly.', [])['supported'] is None
    assert local_reflect('', CHUNKS)['supported'] is None


def test_refusal_does_not_excuse_the_claim_next_to_it():
    answer = 'I cannot find this information in the provided notes. However the patient takes morphine 500 mg.'
    result = local_reflect(answer, CHUNKS)
    assert result['supported'] is False
    assert result['unsupported_claims'] == ['However the patient takes morphine 500 mg.']


def test_drug_missing_from_the_passages_is_caught():
    note = ['[Discharge Medications] 1. Furosemide 40 mg PO daily 2. Lisinopril 10 mg PO daily']
    assert local_reflect('Discharged on furosemide and warfarin daily.', note)['supported'] is False
    assert local_reflect('Discharged on furosemide and lisinopril daily.', note)['supported'] is True
    assert local_reflect('Discharged on Lasix 40 mg daily.', note)['supported'] is True   # a brand of furosemide


def test_lab_named_in_words_matches_its_abbreviation():
    note = ['[Pertinent Results] Urinalysis with nitrites, WBC 12.0, creatinine 0.8.']
    assert local_reflect('The white blood cell count was WBC 12.0.', note)['supported'] is True
    assert local_reflect('The white blood cell count was 12.0.', note)['supported'] is True
    assert local_reflect('The white blood cell count was 0.8.', note)['supported'] is False


def test_partial_refusal_is_not_a_claim():
    note = ['[Discharge Instructions] Contact your doctor if your blood sugar is above 300.']
    said = 'I cannot find the blood pressure in the provided notes.'
    assert local_reflect(f'{said} Contact the doctor if the blood sugar is above 300.', note)['supported'] is True
    assert local_reflect(f'{said} Contact the doctor if the blood sugar is above 500.', note)['supported'] is False
    joined = 'I cannot find the blood pressure in the provided notes, but the patient takes morphine 500 mg.'
    assert local_reflect(joined, note)['supported'] is False


def test_side_or_trend_cannot_be_reversed():
    note = ['[Discharge Diagnosis] Cellulitis of the left leg, improved on antibiotics.']
    assert local_reflect('Cellulitis of the left leg improved.', note)['supported'] is True
    assert local_reflect('Cellulitis of the right leg improved.', note)['supported'] is False
    assert local_reflect('Cellulitis of the left leg worsened.', note)['supported'] is False


def test_facts_from_two_patients_do_not_support_one_claim():
    chunks = [{'chunk_text': '[Discharge Medications] 1. Furosemide 40 mg PO daily', 'hadm_id': 1},
              {'chunk_text': '[Discharge Diagnosis] Acute ischemic stroke', 'hadm_id': 2}]
    joined = 'The patient with acute ischemic stroke was discharged on furosemide 40 mg daily.'
    assert local_reflect(joined, chunks)['supported'] is False
    assert local_reflect('Discharged on furosemide 40 mg daily.', chunks)['supported'] is True


# Fabricated passages for the rules added after the stress test.
NOTE = [
    '[Discharge Medications] 1. Donepezil 10 mg PO daily 2. Cephalexin 500 mg PO QID',
    '[Pertinent Results] Sodium 136, creatinine 0.9, no ketones present.',
    '[Physical Exam] Vitals: BP 138/84, HR 82, RR 26. No chest pain, no fevers.',
    '[History of Present Illness] An 84 year old with a urinary tract infection.',
]


def test_number_from_elsewhere_in_the_note_is_caught():
    assert local_reflect('Donepezil 500 mg PO daily.', NOTE)['supported'] is False
    assert local_reflect('Sodium was 0.9.', NOTE)['supported'] is False
    assert local_reflect('Donepezil 10 mg PO daily.', NOTE)['supported'] is True


def test_list_numbering_is_not_a_value():
    # "1." sits next to Donepezil in the note, but only as list numbering
    assert local_reflect('Donepezil 1 mg PO daily.', NOTE)['supported'] is False
    quoted = '1. Donepezil 10 mg PO daily 2. Cephalexin 500 mg PO QID'
    assert local_reflect(quoted, NOTE)['supported'] is True


def test_finding_recorded_as_absent_cannot_be_asserted():
    assert local_reflect('The patient had chest pain and fevers.', NOTE)['supported'] is False
    assert local_reflect('No chest pain and no fevers were recorded.', NOTE)['supported'] is True


def test_paraphrased_vitals_and_ages_pass():
    assert local_reflect('Vitals on exam: respiratory rate 26.', NOTE)['supported'] is True
    assert local_reflect('Vitals on exam: blood pressure 138/84.', NOTE)['supported'] is True
    assert local_reflect('Vitals on exam: blood pressure 136/84.', NOTE)['supported'] is False
    assert local_reflect('The 84 year old had a urinary tract infection.', NOTE)['supported'] is True


def test_lone_value_is_still_checked():
    assert local_reflect('31.', NOTE)['supported'] is False
    assert local_reflect('8.4.', NOTE)['supported'] is False
    assert local_reflect('26.', NOTE)['supported'] is True   # RR 26, not list numbering
    assert local_reflect('136.', NOTE)['supported'] is True
