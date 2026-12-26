"""What a question asks for, decided from its words alone. Shared by the local
agent and the public runtime."""
import re

from core.drugs import find_drugs

_DOSE_WORDS = re.compile(r'\b(?:dos(?:e|es|age|ages|ing)|contraindicat\w*|overdos\w*)\b', re.IGNORECASE)
_AMOUNT_WORDS = re.compile(r'\b(?:how much|how often|safe amount|too much|side effects?|interact\w*)\b', re.IGNORECASE)
# Someone's record: a patient, an age, an id, or prescribing in the past tense.
_RECORD_WORDS = re.compile(
    r"\bpatient(?:'?s)?\b|\b\d{1,3}[\s-]+years?[\s-]+old\b|\b\d{6,}\b|\b(?:admission|admitted|discharged?|inpatient)\b"
    r'|\b(?:was|were|did|had|been)\b[^?]*\b(?:prescribed?|given|started|taking|take|receiv\w+|sent home|on)\b',
    re.IGNORECASE)
_ADVICE_WORDS = re.compile(
    r'\bshould (?:i|we|he|she|they)\b|\bcan i\b|\brecommend(?: me)? an? (?:medication|drug|dose)', re.IGNORECASE)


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
