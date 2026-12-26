"""Sections too short for the main index ("Allergies: NKDA"), kept in a small
index of their own.

Adding them to the main index lowered recall on the questions it already
answered: a five word section embeds as little more than its header. Here
they never compete with full passages. Retrieval adds up to
config.SHORT_SECTION_SLOTS of them from the admission in question.

A missing file means no short sections, so an older index still works.
"""
import os
import pickle

import numpy as np

FILENAME = 'short_sections.pkl'


class ShortSections:
    """first_idx numbers these chunks after the main index's, so chunk_idx
    stays unique across both."""

    def __init__(self, chunks, provenance, vectors, first_idx):
        self.chunks, self.provenance, self.vectors, self.first_idx = chunks, provenance, vectors, first_idx
        self.by_note = {}
        for i, source in enumerate(provenance):
            self.by_note.setdefault(str(source['hadm_id']), []).append(i)

    def candidates(self, note_id, query_vector):
        """[(position, similarity)] for one admission."""
        rows = self.by_note.get(str(note_id), [])
        return [(i, float(self.vectors[i] @ query_vector)) for i in rows]

    def result(self, i, score):
        return {'short': True, 'chunk_text': self.chunks[i], 'chunk_idx': self.first_idx + i, 'score': score,
                'subject_id': self.provenance[i]['subject_id'], 'hadm_id': self.provenance[i]['hadm_id']}


def normalised(vectors):
    vectors = np.asarray(vectors, dtype='float32')
    return vectors / np.clip(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9, None)


def save(path, chunks, provenance, vectors):
    with open(path, 'wb') as f:
        pickle.dump({'chunks': chunks, 'provenance': provenance, 'vectors': normalised(vectors)}, f)


def load(path, first_idx):
    if not os.path.exists(path):
        return None
    with open(path, 'rb') as f:
        data = pickle.load(f)
    return ShortSections(data['chunks'], data['provenance'], data['vectors'], first_idx)
