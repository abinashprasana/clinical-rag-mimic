"""Which lines of the note each sentence of an answer rests on.

For the interface: it decides nothing about whether an answer is shown. A line
is marked only when it holds the sentence's values and drugs next to words the
sentence also uses, or, for a sentence without values, most of its words. That
means "these words are in the note", not that the answer is right. When no
line qualifies the sentence points at a passage at most, and says so.
"""
import re

from agent.reflection import _ABBREVIATIONS, _GENERIC_ANCHORS, _is_refusal, _numbers, _content_words, _tokens
from core.drugs import ingredients
from core.notes import stem

_HEADER = re.compile(r'^\[[^\]]+\]\s*')
# Line breaks, sentence ends (not the dot of "1." or "E. coli", but that of
# "hospital day 1."), and the start of a numbered item written on the same line
# as the one before it.
_BREAK = re.compile(r'\n+|(?<=[.!?;])(?<!^\d\.)(?<!^\d\d\.)(?<!\s\d\.)(?<!\s\d\d\.)(?<!\b[A-Z]\.)\s+|(?<=\bday \d\.)\s+'
                    r'|(?<!\bday)\s+(?=\d{1,2}\.\s+[A-Z])',
                    re.MULTILINE)
_ITEM_NUMBER = re.compile(r'^\d{1,2}\.\s+')
_COMMA = re.compile(r',\s+')
# Words that say who the patient is ("the 81 year old", "the heart failure
# patient") are not what the sentence reports.
_WHO = re.compile(r'\b\d{1,3}[\s-]*years?[\s-]*old\b|\bthe\s+(?:[\w-]+\s+){0,6}?patient\b', re.IGNORECASE)
_LEAD_IN = re.compile(r'(?:at|on|upon|during|after|before|as|apart|based|according)\b', re.IGNORECASE)
_JOIN = re.compile(r'[,;]\s+|\s+and\s+', re.IGNORECASE)


def _pieces(text, separator, start=0, end=None):
    """(start, end) of the stretches of text between separators, trimmed."""
    end = len(text) if end is None else end
    at = start
    for match in separator.finditer(text, start, end):
        if text[at:match.start()].strip():
            yield at, match.start()
        at = match.end()
    if text[at:end].strip():
        yield at, end


def _lines(chunk_text):
    """The smallest stretches worth marking: a sentence or list item, or one
    value of a run of labs or vitals."""
    header = _HEADER.match(chunk_text)
    for start, end in _pieces(chunk_text, _BREAK, header.end() if header else 0):
        line = chunk_text[start:end]
        if (line.count(', ') >= 2 and len(_numbers(line)) >= 2) or (', ' in line and len(ingredients(line)) >= 2):
            yield from _pieces(chunk_text, _COMMA, start, end)
        else:
            yield start, end


def _words(text):
    """Stems of the words that carry meaning, with lab names in words also
    given as their abbreviations."""
    words = _content_words(text) - _GENERIC_ANCHORS
    short = set().union(*(_ABBREVIATIONS.get(w, set()) for w in words)) & {'bp', 'hr', 'rr', 'wbc', 'temp', 'sat', 'hgb'}
    return {stem(w) for w in words if not w.isdigit()} | short


def _best_line(part, whole, lines):
    part = _WHO.sub(' ', _ITEM_NUMBER.sub('', part))
    values, drugs = _numbers(part), ingredients(part)
    words = _words(part)
    best, best_score = None, 0
    for line in lines:
        if values - line['values'] or drugs - line['drugs']:
            continue
        shared = len(words & line['words'])
        if values:
            # "and 60 mg at discharge" may leave its subject to the rest of the sentence.
            enough = shared or not words or whole & line['words']
        else:
            enough = words and (drugs or shared * 2 >= len(words)) and shared >= (1 if drugs or len(words) <= 2 else 2)
        # The section name settles ties: "before admission" means the admission list.
        score = shared + 0.1 * len(whole & line['words']) + 0.6 * len(whole & line['section'])
        if enough and score > best_score:
            best, best_score = line, score
    return best


def trace(answer, passages):
    """[{start, end, marks: [{chunk_idx, start, end}], passage}] for each
    sentence of the answer. Offsets are into the answer and into chunk_text.
    passage is the closest chunk_idx when no exact line was found."""
    lines = [
        {'chunk_idx': p['chunk_idx'], 'start': start, 'end': end, 'values': _numbers(text) | set(re.findall(r'\d+(?:\.\d+)?', text)),
         'drugs': ingredients(text), 'words': _words(text) | {t for t in _tokens(text) if len(t) <= 4},
         'section': {stem(w) for w in _content_words((_HEADER.match(p['chunk_text']) or [''])[0])}}
        for p in passages for start, end in _lines(p['chunk_text']) for text in [p['chunk_text'][start:end]]
    ]
    traced = []
    for start, end in _pieces(answer or '', _BREAK):
        sentence = answer[start:end]
        if _is_refusal(sentence):
            continue
        whole = _words(sentence)
        marks = []
        parts = [sentence[a:b] for a, b in _pieces(sentence, _JOIN)]
        # "At discharge, ..." and "On exam, ..." only introduce the rest.
        said = [p for p in parts if _numbers(p) or ingredients(p) or not _LEAD_IN.match(p)] or parts
        for part in said:
            line = _best_line(part, whole, lines)
            mark = line and {k: line[k] for k in ('chunk_idx', 'start', 'end')}
            if mark and mark not in marks:
                marks.append(mark)
        passage = None
        if not marks:
            shared = {p['chunk_idx']: len(whole & _words(p['chunk_text'])) for p in passages}
            passage = max(shared, key=shared.get) if any(shared.values()) else None
        traced.append({'start': start, 'end': end, 'marks': marks, 'passage': passage})
    return traced
