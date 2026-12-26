"""Drug names in text, from core/drug_names.tsv (built from RxTerms by
scripts/build_drug_names.py). Used to route dose questions, to send openFDA
nothing but a known drug name, and to catch a drug an answer names that its
passages do not. No model and no network."""
from functools import lru_cache
import os
import re

_PATH = os.path.join(os.path.dirname(__file__), 'drug_names.tsv')
_WORD = re.compile(r"[a-z][a-z'-]*")


@lru_cache(maxsize=1)
def _names():
    with open(_PATH, encoding='utf-8') as f:
        rows = (line.rstrip('\n').split('\t') for line in f)
        names = {tuple(name.split()): frozenset(ingredients.split('+')) for name, ingredients in rows}
    return names, max(len(name) for name in names)


def find_drugs(text):
    """{name as written: its ingredients}, longest names first, so "insulin
    glargine" is one drug and a brand counts as what it contains."""
    names, longest = _names()
    words = _WORD.findall(text.lower())
    found, i = {}, 0
    while i < len(words):
        for size in range(min(longest, len(words) - i), 0, -1):
            candidate = tuple(words[i:i + size])
            if candidate in names:
                found[' '.join(candidate)] = names[candidate]
                i += size
                break
        else:
            i += 1
    return found


def ingredients(text):
    return set().union(*find_drugs(text).values())


def with_generic_names(text):
    """The text with single ingredient brand names written as the generic, so
    "Lasix 40 mg" and "furosemide 40 mg" compare equal."""
    for name, contents in find_drugs(text).items():
        if len(contents) == 1 and name not in contents:
            text = re.sub(rf'\b{re.escape(name)}\b', next(iter(contents)), text, flags=re.IGNORECASE)
    return text


def first_drug(text):
    return next(iter(find_drugs(text)), None)
