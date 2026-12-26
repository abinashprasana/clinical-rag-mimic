"""Builds a FAISS index + chunk store from the fully synthetic demo notes in
demo/notes.py, writing to outputs_demo/ -- a separate,
git-safe directory from outputs/ (which holds the real MIMIC-IV-derived
index and must never be committed).

Reuses the same chunking (chunking.section_chunk) and embedding/index logic
(embeddings.py) the real pipeline uses, so the demo index is retrieved and
generated against exactly the same way -- just pointed at synthetic data.

Run once, whenever demo/notes.py changes:
    python demo/build_index.py

To actually serve from this index instead of the real one, set in .env:
    OUTPUT_DIR=outputs_demo/
    DATASET_LABEL=Synthetic demo (fabricated notes; no patient data; real MIMIC-IV-Note data requires credentialed PhysioNet access)
"""
import os
import pickle

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

import core.chunking as chunking
from core import short_sections
import config
from demo.notes import DEMO_NOTES

DEMO_OUTPUT_DIR = 'outputs_demo'


def main():
    os.makedirs(DEMO_OUTPUT_DIR, exist_ok=True)

    print(f'Chunking {len(DEMO_NOTES)} synthetic notes...')
    all_chunks, provenance, short_chunks, short_provenance = [], [], [], []
    for note in DEMO_NOTES:
        source = {'subject_id': note['subject_id'], 'hadm_id': note['hadm_id']}
        note_chunks, note_short = chunking.section_chunk(note['text']), chunking.short_sections(note['text'])
        all_chunks.extend(note_chunks)
        provenance.extend([source] * len(note_chunks))
        short_chunks.extend(note_short)
        short_provenance.extend([source] * len(note_short))

    print(f'Total chunks: {len(all_chunks)}')

    print(f'Loading {config.EMBEDDING_MODEL}...')
    model = SentenceTransformer(config.EMBEDDING_MODEL)

    # The index may embed contextual text; chunks_data.pkl keeps the plain
    # chunks, which the public runtime and the evidence view read.
    index_texts = chunking.contextual_texts(all_chunks, provenance) if config.CONTEXTUAL_INDEX else all_chunks
    embeddings = model.encode(index_texts, show_progress_bar=False).astype('float32')
    faiss.normalize_L2(embeddings)

    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings)
    print(f'FAISS index built: {index.ntotal} vectors, dimension {embeddings.shape[1]}.')

    faiss.write_index(index, os.path.join(DEMO_OUTPUT_DIR, 'faiss_index.index'))
    with open(os.path.join(DEMO_OUTPUT_DIR, 'chunks_data.pkl'), 'wb') as f:
        pickle.dump({'chunks': all_chunks, 'provenance': provenance}, f)

    short_texts = chunking.contextual_texts(all_chunks + short_chunks, provenance + short_provenance)
    short_sections.save(os.path.join(DEMO_OUTPUT_DIR, short_sections.FILENAME), short_chunks, short_provenance,
                        model.encode(short_texts[len(all_chunks):], show_progress_bar=False))
    print(f'Short sections: {len(short_chunks)}')

    print(f'Saved {DEMO_OUTPUT_DIR}/faiss_index.index and {DEMO_OUTPUT_DIR}/chunks_data.pkl')


if __name__ == '__main__':
    main()
