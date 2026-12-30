"""What a question asks for, decided from its words alone. Shared by the local
agent and the public runtime."""
import re

from core.drugs import find_drugs

_DOSE_WORDS = re.compile(r'\b(?:dos(?:e|es|age|ages|ing)|contraindicat\w*|overdos\w*)\b', re.IGNORECASE)
_AMOUNT_WORDS = re.compile(r'\b(?:how much|how often|safe amount|too much|side effects?|interact\w*)\b', re.IGNORECASE)
# Someone's record: a patient, an age, an id, or prescribing in the past tense.
_RECORD_WORDS = re.compile(
    r"\bpatient(?:'?s)?\b|\b\d{1,3}[\s-]+years?[\s-]+old\b|\b\d{6,}\b|\b(?:admission|admitted|discharged?|inpatient)\b"
    r'|\b(?:was|were|did|had|been)\b[^?]*\b(?:prescribed?|given|started|taking|take|receiv\w+|sent home|on)\b'
    r'|\b(?:was|were|did|had)\b[^?]*\bdos(?:e|age)s?\b|\btheir\s+(?:[\w-]+\s+){0,2}dos(?:e|age)s?\b',   # "Did the dose change?"
    re.IGNORECASE)
_ADVICE_WORDS = re.compile(
    r'\bshould (?:i|we|he|she|they)\b|\bcan i\b|\brecommend(?: me)? an? (?:medication|drug|dose)', re.IGNORECASE)


# Chart shorthand with one likely meaning in a question. Shorthand that means
# different things to different staff (PT, MS, BS) is left as typed.
_SHORTHAND = [(re.compile(rf'(?<![\w/])(?:{short})(?![\w/])', flags), full) for short, full, flags in (
    (r'(\d{1,3})\s*(?:yo|y/o)', r'\1 year old', re.I), (r'abx', 'antibiotics', re.I),
    (r'pmhx?', 'past medical history', re.I), (r'pshx?', 'past surgical history', re.I),
    (r'fhx', 'family history', re.I), (r'h/o', 'history of', re.I), (r'hx', 'history', re.I),
    (r'dx', 'diagnosis', re.I), (r'tx', 'treatment', re.I), (r'sx', 'symptoms', re.I), (r'ppx', 'prophylaxis', re.I),
    (r'meds', 'medications', re.I), (r'f/u', 'follow-up', re.I), (r's/p', 'after', re.I), (r'w/o', 'without', re.I),
    (r'dispo', 'disposition', re.I), (r'cxr', 'chest x-ray', re.I), (r'ucx', 'urine culture', re.I),
    (r'bcx', 'blood culture', re.I), (r'prbcs?', 'packed red blood cells', re.I), (r'lvef', 'ejection fraction', re.I),
    (r'pna', 'pneumonia', re.I), (r'[Pp]t', 'patient', 0), (r'SOB', 'shortness of breath', 0), (r'CP', 'chest pain', 0),
)] + [(re.compile(r'(?<![\w/])w/(?=\s|\w)', re.I), 'with ')]
# "AC" is a blood thinner on a ward round, before meals on a prescription and
# a joint in the shoulder, so only the words around it can settle it.
_AC = re.compile(r'\b((?i:any|on|need|needs|which|what|home|chronic|long-term|started|start|held|hold|resume|resumed)\s+)AC\b(?!\s*(?:joint|separation|meals?|and HS))')
_DC = re.compile(r"(?<![\w/])d/c(?P<past>'?e?d)?(?![\w/])", re.IGNORECASE)
# Everyday names. The chart's own word is added, not swapped in.
_EVERYDAY = [(re.compile(rf'\b({said})\b', re.IGNORECASE), full) for said, full in (
    (r'long[- ]term (?:blood )?sugar', 'hemoglobin A1c'), (r'average (?:blood )?sugar', 'hemoglobin A1c'),
    (r'bad cholesterol', 'LDL'), (r'good cholesterol', 'HDL'), (r'water (?:pills?|tablets?)', 'diuretic'),
    (r'blood thinners?', 'anticoagulant'),
)]


def spell_out(question):
    """The question with chart shorthand and a few everyday names given in the
    chart's own words, for searching and answering. The user keeps seeing what
    they typed."""
    def dc(match):
        # "Why was Lasix d/c'd?" is stopped; "when was the patient d/c'd?" is sent home.
        drugs = find_drugs(question)
        if match['past']:
            return 'stopped' if drugs else 'discharged'
        after = question[match.end():]
        if drugs and find_drugs(' '.join(after.split()[:2])) and not _DOSE_WORDS.search(after):
            return match[0]   # "D/c Lasix?" may mean stop it or discharged on it
        return 'discharge'

    question = _DC.sub(dc, question)
    question = _AC.sub(r'\1anticoagulation', question)
    for short, full in _SHORTHAND:
        question = short.sub(full, question)
    for said, full in _EVERYDAY:
        if full.lower() not in question.lower():
            question = said.sub(rf'\1 ({full})', question)
    # The note says furosemide where the question says Lasix.
    for name, contents in find_drugs(question).items():
        generic = ' and '.join(sorted(contents))
        if name not in contents and generic not in question.lower():
            question = re.sub(rf'\b({re.escape(name)})\b', rf'\1 ({generic})', question, count=1, flags=re.IGNORECASE)
    return re.sub(r'  +', ' ', question)


# Tests and studies that go by one name or a few. A paraphrase such as "blood
# sugar" is left out on purpose: absence only means something for an exact name.
_NAMED_TESTS = [set(names.split('|')) for names in (
    'a1c|hba1c|glycated hemoglobin', 'troponin|trop|tnt', 'inr', 'lactate|lactic acid', 'procalcitonin', 'ferritin',
    'ldl', 'hdl', 'triglycerides', 'cholesterol', 'tsh|thyroid stimulating', 'bnp|probnp|natriuretic', 'd-dimer',
    'crp|c-reactive', 'esr|sedimentation', 'lipase', 'amylase', 'bilirubin|tbili', 'alt|sgpt', 'ast|sgot', 'albumin',
    'ammonia', 'vitamin b12|b12', 'folate', 'psa', 'cortisol', 'fibrinogen', 'fev1|spirometry|pulmonary function',
    'colonoscopy', 'endoscopy|egd', 'bronchoscopy', 'echocardiogram|echo|tte|tee', 'mri|magnetic resonance',
    'ct|cat scan|computed tomography', 'ultrasound|sonogram', 'biopsy|pathology', 'eeg', 'lumbar puncture|csf',
    'stress test', 'sleep study|polysomnography', 'bone density|dexa', 'mammogram', 'angiogram|angiography|catheterization',
    'platelet|platelets|plt', 'magnesium|mg', 'phosphate|phos', 'calcium|ca',
)]


_MEDICATION_WORDS = re.compile(r'\b(?:medications?|medicines?|meds|drugs?|supplements?|prescri\w+)\b', re.IGNORECASE)


def _names(names, text):
    return any(re.search(rf'(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])', text) for n in names)


def missing_test(question, note_text):
    """True when the question asks for a named test and the note never
    mentions it. The nearest passage is then some other lab value, and the
    generator tends to read that out."""
    if _MEDICATION_WORDS.search(question):
        return False   # "cholesterol medications" asks for drugs, not a lipid panel
    question, note_text = question.lower(), note_text.lower()
    asked = [names for names in _NAMED_TESTS if _names(names, question)]
    return bool(asked) and not any(_names(names, note_text) for names in asked)


def without_missing_tests(parts, note_text):
    """(parts the note may answer, a sentence naming the ones it cannot). A
    half that has to be left out is said, not dropped in silence."""
    missing = [part for part in parts if missing_test(part, note_text)]
    kept = [part for part in parts if part not in missing]
    said = ' '.join(f'The note does not mention this: "{part}"' for part in missing) if kept else ''
    return kept, said


def asks_about_drug_label(question):
    """True for a general drug question ("usual dose of apixaban"), False when
    the dose asked for is one recorded in a note ("what dose of furosemide was
    the heart failure patient discharged on")."""
    if _ADVICE_WORDS.search(question):
        return True
    if _RECORD_WORDS.search(question):
        return False
    return bool(_DOSE_WORDS.search(question)
                or (_AMOUNT_WORDS.search(question) and find_drugs(question)))
