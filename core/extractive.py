"""Extractive answering: decompose, retrieve per part, select verbatim evidence.

The generative path asks FLAN-T5 to write an answer from the passages. On the
evaluation dev split it cut medication lists short, answered only one half of
two-part questions, and almost never said the notes lacked the answer. This
module answers by selection instead:

1. Decompose a two-part question ("X, and which Y?") into parts, as in
   decomposed prompting (Khot et al., ICLR 2023) and Self-Ask (Press et al.,
   2023). Each part is retrieved separately.
2. Split the retrieved passages into answer units: sentences, except that a
   numbered list (a medication list) stays one unit so it is never cut short.
3. Score every unit against its part with a local cross encoder and keep the
   best one. Returning note text verbatim, as extractive EHR QA does (emrQA,
   Pampari et al., 2018), means no dose or value can be paraphrased wrongly.
4. Refuse when no unit scores above a threshold ("negative rejection", Chen et
   al., AAAI 2024). The threshold is chosen on the dev split only.
"""
import re

import config

_PART_SPLIT = re.compile(
    r',?\s+and\s+(?=(?:(?:over|for|by|at|in)\s+)?(?:which|what|how|when|where|who|did|does|is|was|were)\b)',
    re.IGNORECASE)
# "the heart failure patient", "the 45 year old with new diabetes",
# "the patient with the upper gastrointestinal bleed"
_PATIENT = re.compile(
    r"\bthe\s+(?:(?!(?:the|of|in|on|at|for)\b)[\w']+\s+){0,5}?(?:patient|year old)"
    r"(?:\s+(?:with|who|treated|admitted|newly|diagnosed)\b[^,?]*)?", re.IGNORECASE)
_BARE_PATIENT = re.compile(r'\bthe patient\b(?!\s+(?:with|who|treated|admitted))', re.IGNORECASE)
_SENTENCE_SPLIT = re.compile(r'(?<=[.!?])\s+(?=[A-Z])')
_NUMBERED_ITEM = re.compile(r'(?:^|\s)\d{1,2}\.\s+[A-Za-z]')
_HEADER = re.compile(r'^\[[^\]]+\]\s*')

_reranker = None


def get_reranker():
    global _reranker
    if _reranker is None:
        from sentence_transformers import CrossEncoder
        _reranker = CrossEncoder(config.EXTRACTIVE_RERANKER)
    return _reranker


def decompose(question):
    """Split a two-part question into self-contained parts. A part that does
    not name the patient gets the patient phrase from the other part, so
    "What was the creatinine of the heart failure patient, and which
    supplement was prescribed?" asks both parts about the same patient."""
    parts = [p.strip(' ,?') for p in _PART_SPLIT.split(question) if p.strip(' ,?')]
    if len(parts) < 2:
        return [question]
    def named(part):
        match = _PATIENT.search(part)
        return match.group(0) if match and not _BARE_PATIENT.fullmatch(match.group(0)) else None

    patient = next((p for p in map(named, parts) if p), None)
    out = []
    for part in parts:
        if patient and not named(part):
            if _BARE_PATIENT.search(part):
                part = _BARE_PATIENT.sub(patient, part, count=1)
            else:
                part = f'{part} for {patient}'
        out.append(part + '?')
    return out


def is_list_unit(unit):
    """True for a numbered list unit, such as a medication list."""
    return len(_NUMBERED_ITEM.findall(unit)) >= 2


def answer_units(chunk_text):
    """Sentences of a passage, with a numbered list kept as one unit."""
    body = _HEADER.sub('', chunk_text).strip()
    if is_list_unit(body):
        return [body]
    return [s.strip() for s in _SENTENCE_SPLIT.split(body) if len(s.split()) >= 3]


def information_need(question):
    """The question without its patient description. Retrieval has already
    used the description to find the right note; left in, it makes the
    selector prefer a sentence that repeats the description over the one
    that answers the question."""
    need = _PATIENT.sub('', question)
    need = re.sub(r'\b(?:for|of|in|did|does|was|is)\s*(?=[?,]|$)', '', need.strip())
    return re.sub(r'\s+', ' ', need).strip(' ,') or question


def _whole_section(chunk):
    """A short section with its name, "Allergies: No known drug allergies.",
    since the body alone often does not say what it is about."""
    text = re.sub(r'^\[([^\]]+)\]\s*', r'\1: ', chunk['chunk_text'])
    return text if text.endswith('.') else text + '.'


def best_unit(question, chunks, reranker=None, top_chunks=None):
    """(score, unit, chunk) for the highest scoring unit in the first
    top_chunks retrieved chunks (default config.EXTRACTIVE_TOP_CHUNKS) and in
    every short section, or None."""
    top_chunks = config.EXTRACTIVE_TOP_CHUNKS if top_chunks is None else top_chunks
    full = [c for c in chunks if not c.get('short')][:top_chunks]
    candidates = [(unit, chunk) for chunk in full for unit in answer_units(chunk['chunk_text'])]
    candidates += [(_whole_section(chunk), chunk) for chunk in chunks if chunk.get('short')]
    if not candidates:
        return None
    need = information_need(question)
    scores = (reranker or get_reranker()).predict([(need, unit) for unit, _ in candidates])
    best = max(range(len(candidates)), key=lambda i: float(scores[i]))
    return float(scores[best]), candidates[best][0], candidates[best][1]


def quoted_answer(part_evidence, threshold=None, reranker=None):
    """The best verbatim unit for each part, or None unless every part has one
    that scores at least config.QUOTE_THRESHOLD. Shown in place of a draft the
    faithfulness check rejected."""
    threshold = config.QUOTE_THRESHOLD if threshold is None else threshold
    units = []
    for part, chunks in part_evidence:
        found = best_unit(part, chunks, reranker)
        if not found or found[0] < threshold:
            return None
        units.append(found[1])
    return ' '.join(dict.fromkeys(units)) or None


def extractive_answer(parts_with_chunks, threshold=None, reranker=None):
    """parts_with_chunks: [(part question, retrieved chunks)]. Returns the
    joined verbatim units, or None when no part clears the threshold."""
    threshold = config.EXTRACTIVE_THRESHOLD if threshold is None else threshold
    units = []
    for part, chunks in parts_with_chunks:
        found = best_unit(part, chunks, reranker)
        if found and found[0] >= threshold and found[1] not in units:
            units.append(found[1])
    if not units:
        return None
    return ' '.join(u if u.endswith(('.', '!', '?')) else u + '.' for u in units)


_BEFORE_ADMISSION = re.compile(
    r'\b(?:before|prior to|on)\s+(?:the\s+)?(?:admission|coming|hospital)|\bhome (?:medication|med)s?\b', re.IGNORECASE)
_IN_HOSPITAL = re.compile(
    r'\b(?:in (?:the )?hospital|during (?:the |their )?(?:admission|stay|hospital\w*)|as an? inpatient|while (?:admitted|inpatient))\b',
    re.IGNORECASE)
_TAKING = re.compile(r'\b(?:medic\w*|meds?|drugs?|dos(?:e|age)|taking|take|took)\b', re.IGNORECASE)


def admission_medications(question, chunks):
    """The "Medications on Admission" passage when the question asks what the
    patient took before admission. Its wording is so close to the discharge
    list that similarity alone often quotes the wrong one."""
    if not (_BEFORE_ADMISSION.search(question) and _TAKING.search(question)) or 'discharge' in question.lower():
        return None
    return next((c for c in chunks if c['chunk_text'].lower().startswith('[medications on admission]')), None)


def hospital_course_first(question, chunks):
    """For treatment given during the stay, the hospital course ahead of the
    medication lists, which only say what the patient went home on."""
    if not _IN_HOSPITAL.search(question) or 'discharge' in question.lower():
        return chunks
    course = [c for c in chunks if c['chunk_text'].lower().startswith('[brief hospital course]')]
    lists = [c for c in chunks if re.match(r'\[(?:discharge medications|medications on admission)\]', c['chunk_text'].lower())]
    return course + [c for c in chunks if c not in course and c not in lists] + lists if course else chunks


def hybrid_answer(part_evidence, generator, judge=None, reranker=None, threshold=None):
    """Answer from [(part question, retrieved chunks)]. Returns (answer, refused).
    A part whose top ranked passage or best unit is a numbered list is
    answered with that list verbatim, and one best answered by a short section
    with that section; any other part is answered by the generator.
    The whole question is refused only when the judge says no to every part
    and no part's best unit reaches the threshold."""
    from core.generation import generate_answer, get_judge, is_answerable
    threshold = config.EXTRACTIVE_THRESHOLD if threshold is None else threshold
    judge = judge or get_judge()
    texts, judged_answerable, best_scores = [], [], []
    for part, chunks in part_evidence:
        if not chunks:
            continue
        chunks = hospital_course_first(part, chunks)
        before_admission = admission_medications(part, chunks)
        if before_admission:
            texts.append(_whole_section(before_admission))
            judged_answerable.append(True)
            best_scores.append(0.0)
            continue
        top_body = _HEADER.sub('', chunks[0]['chunk_text']).strip()
        found = best_unit(part, chunks, reranker)
        quote_short = bool(found and found[2].get('short'))
        if quote_short:
            # Read first, or the generator's short input would cut it off.
            chunks = [found[2]] + [c for c in chunks if c is not found[2]]
        best_scores.append(found[0] if found else float('-inf'))
        judged_answerable.append(is_answerable(part, chunks, judge))
        if is_list_unit(top_body):
            # The top ranked passage is a list (retrieval MRR is about 0.85
            # on the test split): quote it whole.
            texts.append(top_body if top_body.endswith('.') else top_body + '.')
        elif found and is_list_unit(found[1]):
            texts.append(found[1] if found[1].endswith('.') else found[1] + '.')
        elif quote_short and found[0] >= config.SHORT_SECTION_THRESHOLD:
            # The best evidence is a section of a few words: quote it whole.
            texts.append(found[1])
        else:
            texts.append(generate_answer(part, chunks[:config.GENERATION_TOP_K], generator)[0])
    if not texts or (not any(judged_answerable) and max(best_scores) < threshold):
        return None, True
    return ' '.join(dict.fromkeys(texts)), False
