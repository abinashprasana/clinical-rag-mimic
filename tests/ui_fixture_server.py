"""The public app for browser and accessibility checks, with Gemini replaced by
fixed drafts. Everything around the draft is the real code: choosing the
patient, retrieval, the checks, the evidence lines."""
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ['GEMINI_API_KEY'] = ''

import numpy as np

import config

config.PUBLIC_RATE_LIMIT = 100_000

import demo.runtime as runtime
from evals import ui_summary

# What "Gemini" writes, by a word in the question. Anything else gets no draft,
# which is what an outage looks like.
DRAFTS = {
    'furosemide': 'The patient was discharged on furosemide 60 mg PO daily.',
    'weight': 'Their weight went down by 4 kg over the admission.',
    'work': 'The patient works as a landscaper.',
    'potassium': 'The potassium was 9.9.',      # not in any note: the check stops it
    'allerg': 'The patient has a documented allergy to sulfa drugs, which caused hives.',
    'long': ' '.join(['The patient was discharged on furosemide 60 mg PO daily.'] * 40),
}
LABEL = {
    'drug_name': 'metformin', 'matched_brand_name': 'Metformin hydrochloride',
    'dosage_and_administration': 'Individualize dosing [see Section 2] on the basis of effectiveness.',
    'contraindications': 'Severe renal impairment.', 'warnings': None,
    'label_url': 'https://labels.fda.gov/?search=metformin',
}


def _draft(_client, question, _evidence, _deadline, strict=False):
    return next((text for word, text in DRAFTS.items() if word in question.lower()), None)


runtime.get_client = lambda: object()
runtime._semantic_scores = lambda _client, questions, _deadline: np.array([runtime._keyword_scores(q) for q in questions])
runtime._generate_with_gemini = _draft
_real_turn = runtime.run_turn


def _turn(question, **options):
    if 'server error' in question:
        raise RuntimeError('asked to fail')
    if 'slowly' in question:
        time.sleep(3)
    if re.search(r'usual dose of metformin', question):
        return {**runtime._result(None, 'dosage', 'FDA Label Lookup: metformin'), 'fda_result': LABEL}
    return _real_turn(question, **options)


runtime.run_turn = _turn


def _rate(k, n, low, high):
    return {'k': k, 'n': n, 'rate': k / n, 'low': low, 'high': high}


import app as app_module  # noqa: E402  (after the patches above)

app = app_module.app
app.config['TEMPLATES_AUTO_RELOAD'] = True

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5055, debug=False, use_reloader=False, threaded=True)
