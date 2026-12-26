"""Which admission a question is about.

Every answer comes from one patient's note. Similarity alone cannot tell a
question that names a patient from one that does not (the best and second best
notes are as close for "What was the potassium?" as for some questions that
describe the patient), so the question has to say who it means, and the
description has to fit the chosen note. Otherwise the caller asks.

No heavy dependencies: the public runtime uses this too.
"""
from dataclasses import dataclass
import re

import config

_SECTION = re.compile(r'^\[([^\]]+)\]\s*')
# Sections that say who the patient is and why they came in. A word from the
# rest of the note is no description: a plan "to reduce stroke risk" does not
# make someone the stroke patient.
_IDENTITY_SECTIONS = {'chief complaint', 'history of present illness', 'past medical history', 'discharge diagnosis'}
_TITLE_SECTIONS = {'chief complaint', 'discharge diagnosis'}

_AGE = re.compile(r'\b(\d{1,3})[\s-]*(?:years?[\s-]*old|y/?o)\b', re.IGNORECASE)
_ID = re.compile(r'\b\d{6,}\b')
_END = (r"(?=\s+(?:have|has|had|did|does|do|was|were|is|are|be|on|take|takes|taking|undergo|receive|report|need|show"
        r"|still|when|before|after|should|see|also|already|use|used|live|go|come|came|sent|discharged|prescribed|given"
        r"|follow|bring|drink|smoke|documented|started|continued|grow|avoid|and (?:which|what|how|when|where|why|who|the)"
        r"|or the)\b|[,;?.]|$)")
_PATIENT = re.compile(
    r"\b(?:the|an?|this|that)\s+((?:(?!(?:the|an?)\b)[\w/-]+\s+){0,6}?)(?:patients?\b(?:'s?)?|years?[\s-]old\b)"
    r"(?:\s+(?:patient\s+)?((?:(?:newly\s+)?diagnosed\s+with|admitted\s+(?:with|for)|treated\s+for|with|who|whose)\s+.+?)" + _END + ')?',
    re.IGNORECASE)

_ABBREVIATIONS = {
    'copd': 'chronic obstructive pulmonary disease', 'chf': 'congestive heart failure', 'gi': 'gastrointestinal',
    'uti': 'urinary tract infection', 'afib': 'atrial fibrillation', 'af': 'atrial fibrillation',
    'mi': 'myocardial infarction', 'cva': 'stroke', 'dvt': 'deep vein thrombosis', 'pe': 'pulmonary embolism',
    'ckd': 'chronic kidney disease', 'cad': 'coronary artery disease', 'htn': 'hypertension', 'dm': 'diabetes',
    'dka': 'diabetic ketoacidosis', 'aki': 'acute kidney injury',
}
# Words that describe no one in particular.
_GENERIC = set('''
a an the this that these those of for in on at with who whose was were is are and or to from by has have had did does
do not no he she his her their its my same other each any all every which what when where why how patient patients
year years old male female man woman gentleman lady elderly older younger adult person individual new newly recent
recently onset acute chronic mild severe left right lower upper admitted admission admit treated treatment diagnosed
diagnosis diagnosis discharge discharged hospital hospitalized note notes record records documented first last
second medication medications medicine drug drugs dose lab labs laboratory test result results value level count
blood pressure heart rate temperature oxygen saturation glucose hemoglobin sodium potassium creatinine platelet
white cell exam vitals condition disposition followup follow up instructions allergy allergies allergic history
family social pain fever stable home day days week weeks after before during stay course follow prescribed given
'''.split())


def stem(word):
    return re.sub(r'(?:ing|ed|es|s|ic|e)$', '', word) if len(word) > 4 else word


def _words(text):
    """Content word stems, with common chart abbreviations also spelled out."""
    raw = re.findall(r'[a-z0-9]+', text.lower())
    spelled = [w for word in raw for w in _ABBREVIATIONS.get(word, '').split()]
    return {stem(w) for w in raw + spelled if w not in _GENERIC and (len(w) > 2 or w in _ABBREVIATIONS)}


@dataclass
class Choice:
    """The admission a question is about, or why there isn't one: 'vague' (it
    names nobody), 'unknown' (nobody fits), 'close' (several fit) or
    'several' (it names more than one patient)."""
    note_id: str | None
    problem: str | None = None


class NoteDirectory:
    def __init__(self, chunks, provenance):
        identity, titles, whole = {}, {}, {}
        self.subjects = {}
        for chunk, source in zip(chunks, provenance):
            note_id = str(source['hadm_id'])
            self.subjects.setdefault(str(source['subject_id']), set()).add(note_id)
            header = _SECTION.match(chunk)
            section, body = (header.group(1).lower(), chunk[header.end():]) if header else ('', chunk)
            whole.setdefault(note_id, []).append(body)
            if section in _IDENTITY_SECTIONS:
                identity.setdefault(note_id, []).append(body)
            if section in _TITLE_SECTIONS:
                titles.setdefault(note_id, []).append(body)
        self.text = {note_id: ' '.join(bodies) for note_id, bodies in whole.items()}
        self.words, self.ages, self.titles = {}, {}, {}
        for note_id, bodies in whole.items():
            text = ' '.join(identity.get(note_id, bodies))
            words = _words(text)
            words |= {short for short, full in _ABBREVIATIONS.items() if _words(full) <= words}
            self.words[note_id] = words
            self.ages[note_id] = {int(a) for a in _AGE.findall(text)}
            self.titles[note_id] = _words(' '.join(titles.get(note_id, []))) & words

    def __contains__(self, note_id):
        return str(note_id) in self.words

    def _fitting(self, phrase):
        """Notes a patient description fits: the same age, and at least half
        of its content words. None when the phrase describes nobody."""
        age = _AGE.search(phrase)
        described = _words(_AGE.sub(' ', phrase))
        if not age and not described:
            return None
        return {
            note_id for note_id, words in self.words.items()
            if (not age or int(age.group(1)) in self.ages[note_id])
            and (not described or len(described & words) * 2 >= len(described) or bool(age and self.ages[note_id]))
        }

    def _by_condition(self, question):
        """The one note whose complaint and diagnosis share the most words
        with a question that names a condition but no patient ("What
        triggered the COPD exacerbation?")."""
        asked = _words(question)
        shared = {note_id: len(asked & title) for note_id, title in self.titles.items()}
        best = max(shared.values(), default=0)
        notes = {note_id for note_id, n in shared.items() if n == best}
        return notes if best >= 2 and len(notes) == 1 else None

    def choose(self, question, scores):
        """scores() returns {note id: similarity to the question}; it is only
        called when the wording leaves more than one note."""
        ids = _ID.findall(question)
        if ids:
            notes = set().union(*(self.subjects.get(i, {i} & self.words.keys()) for i in ids))
            if not notes:
                return Choice(None, 'unknown')
            return Choice(notes.pop()) if len(notes) == 1 else Choice(None, 'several')

        fits = [self._fitting(match.group(0)) for match in _PATIENT.finditer(question)]
        fits = [f for f in fits if f is not None]
        if not fits:
            by_condition = self._by_condition(question)
            if by_condition is None:
                return Choice(None, 'vague')
            fits = [by_condition]
        if not all(fits):
            return Choice(None, 'unknown')
        candidates = set.intersection(*fits)
        if not candidates:
            return Choice(None, 'several')
        if len(candidates) == 1:
            return Choice(candidates.pop())

        similarity = scores()
        ranked = sorted(candidates, key=lambda n: -similarity.get(n, -1.0))
        if similarity.get(ranked[0], -1.0) - similarity.get(ranked[1], -1.0) < config.NOTE_MATCH_MARGIN:
            return Choice(None, 'close')
        return Choice(ranked[0])


_ASK = {
    'vague': 'Which patient do you mean?',
    'unknown': 'I could not find a patient who fits that description. Which patient do you mean?',
    'close': 'More than one patient fits that description. Which one do you mean?',
    'several': 'I answer about one patient at a time. Which patient should I start with?',
}


def ask_which_patient(problem):
    return f'{_ASK[problem]} Add an age, a condition or an admission ID, for example "the 68 year old with pneumonia".'
