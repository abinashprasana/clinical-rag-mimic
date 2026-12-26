"""Which lines of the note an answer's sentences are linked to."""
from agent.evidence import trace

PASSAGES = [{'chunk_idx': i, 'chunk_text': t} for i, t in enumerate([
    '[Discharge Medications] 1. Furosemide 60 mg PO daily\n2. Apixaban 5 mg PO BID',
    '[Medications on Admission] Furosemide 40 mg PO daily, apixaban 5 mg PO BID.',
    '[Physical Exam] Vitals: BP 148/90, HR 102 irregularly irregular, RR 20. Lungs with crackles.',
    '[Social History] Non-smoker. Lives with spouse.',
])]


def lines(answer):
    text = {p['chunk_idx']: p['chunk_text'] for p in PASSAGES}
    return [[text[m['chunk_idx']][m['start']:m['end']] for m in t['marks']] for t in trace(answer, PASSAGES)]


def test_each_value_gets_its_own_line():
    assert lines('The heart rate was 102. Discharged on furosemide 60 mg daily.') == [
        ['HR 102 irregularly irregular'], ['1. Furosemide 60 mg PO daily']]


def test_section_named_in_the_answer_settles_a_tie():
    assert lines('Before admission the patient took apixaban 5 mg.') == [['apixaban 5 mg PO BID.']]


def test_describing_the_patient_is_not_evidence():
    assert lines('The 74 year old heart failure patient lives with spouse.') == [['Lives with spouse.']]


def test_wrong_value_or_drug_marks_nothing():
    for claim in ('The heart rate was 88.', 'Discharged on warfarin 60 mg daily.'):
        (sentence,) = trace(claim, PASSAGES)
        assert sentence['marks'] == []


def test_quoted_list_marks_every_item_and_refusals_nothing():
    quoted = '1. Furosemide 60 mg PO daily\n2. Apixaban 5 mg PO BID'
    assert lines(quoted) == [['1. Furosemide 60 mg PO daily'], ['2. Apixaban 5 mg PO BID']]
    assert trace('I cannot find this information in the provided notes.', PASSAGES) == []


def test_offsets_point_at_the_sentence():
    answer = 'The heart rate was 102. Lives with spouse.'
    assert [answer[t['start']:t['end']] for t in trace(answer, PASSAGES)] == ['The heart rate was 102.', 'Lives with spouse.']


def test_lines_are_not_cut_at_an_initial_or_a_hospital_day():
    culture = [{'chunk_idx': 0, 'chunk_text': '[Pertinent Results] Urine culture growing E. coli with sensitivities pending. WBC 12.0.'}]
    (sentence,) = trace('The urine culture grew E. coli.', culture)
    assert [culture[0]['chunk_text'][m['start']:m['end']] for m in sentence['marks']] == [
        'Urine culture growing E. coli with sensitivities pending.']
    course = [{'chunk_idx': 0, 'chunk_text': '[Brief Hospital Course] Rate controlled by hospital day 1. Anticoagulation with apixaban was started.'}]
    (sentence,) = trace('Anticoagulation with apixaban was started.', course)
    assert [course[0]['chunk_text'][m['start']:m['end']] for m in sentence['marks']] == ['Anticoagulation with apixaban was started.']
