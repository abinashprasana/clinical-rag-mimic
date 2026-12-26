"""Builds outputs/short_sections.pkl for the local index, leaving the main
index files as they are. Runs offline on this machine.

    python -m core.build_short_sections

train.py runs it after core.embeddings; run it by hand to add short sections
to an existing index. The demo index builds its own in
demo/build_index.py.
"""
import os
import pickle

import pandas as pd
from sentence_transformers import SentenceTransformer

import config
from core import short_sections
from core.chunking import contextual_texts, short_sections as sections_of
from core.embeddings import build_provenance

OUTPUT_DIR = 'outputs'   # where core.data and core.embeddings write


def main():
    notes = pd.read_pickle(os.path.join(OUTPUT_DIR, 'df_notes_pp.pkl'))
    with open(os.path.join(OUTPUT_DIR, 'chunks_data.pkl'), 'rb') as f:
        main_index = pickle.load(f)
    indexed = {p['hadm_id'] for p in main_index['provenance']}

    chunks, sources = [], []
    for row, text in notes['text'].items():
        if notes.loc[row, 'hadm_id'] in indexed:
            found = sections_of(str(text))
            chunks.extend(found)
            sources.extend([row] * len(found))
    provenance = build_provenance(sources, notes)
    print(f'{len(chunks):,} short sections from {len(set(sources)):,} notes.')

    # The context line comes from the note's full sections, so it needs both.
    texts = contextual_texts(main_index['chunks'] + chunks, main_index['provenance'] + provenance)
    vectors = SentenceTransformer(config.EMBEDDING_MODEL).encode(
        texts[len(main_index['chunks']):], batch_size=config.EMBEDDING_BATCH_SIZE, show_progress_bar=True)
    path = os.path.join(OUTPUT_DIR, short_sections.FILENAME)
    short_sections.save(path, chunks, provenance, vectors)
    print(f'Wrote {path}.')


if __name__ == '__main__':
    main()
