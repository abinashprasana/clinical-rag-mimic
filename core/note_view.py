"""Whole notes for the interface: the folder list and one note's sections.

Only fabricated notes are ever listed. A real note can be opened by its
admission id, and app.py allows that from this machine alone.
"""
import re

from config import MIMIC_SECTIONS
from demo.notes import FOLDER_LABELS, SUGGESTED

_HEADER = re.compile(r'^\[([^\]]+)\]\s*')
_ORDER = {name.lower(): i for i, name in enumerate(MIMIC_SECTIONS)}
_AGE = re.compile(r'\b(\d{1,3}) year old\b')


class NoteView:
    def __init__(self, passages):
        """passages: dicts with hadm_id, chunk_idx and chunk_text, in index order."""
        self._notes = {}
        for passage in passages:
            self._notes.setdefault(str(passage['hadm_id']), []).append(passage)
        self.fabricated = bool(self._notes) and all(int(n) in FOLDER_LABELS for n in self._notes)

    def folders(self):
        """[{note_id, label, age}] for the fabricated notes, otherwise []."""
        if not self.fabricated:
            return []
        out = []
        for note_id, passages in self._notes.items():
            age = next((m.group(1) for p in passages if (m := _AGE.search(p['chunk_text']))), None)
            out.append({'note_id': note_id, 'label': FOLDER_LABELS[int(note_id)], 'age': age and int(age)})
        return out

    def note(self, note_id):
        """{note_id, sections: [{chunk_idx, section, offset, text}], suggested}
        in chart order, or None. suggested is empty for real notes. offset is where text starts in the passage, so the
        positions agent.evidence returns can be placed in it."""
        passages = self._notes.get(str(note_id))
        if not passages:
            return None
        sections = []
        for p in passages:
            header = _HEADER.match(p['chunk_text'])
            offset = header.end() if header else 0
            sections.append({'chunk_idx': p['chunk_idx'], 'section': header.group(1) if header else '',
                             'offset': offset, 'text': p['chunk_text'][offset:]})
        sections.sort(key=lambda s: (_ORDER.get(s['section'].lower(), len(_ORDER)), s['chunk_idx']))
        suggested = SUGGESTED.get(int(note_id), []) if self.fabricated else []
        return {'note_id': str(note_id), 'sections': sections, 'suggested': [question for question, _ in suggested]}
