"""Records what the landing page shows: real answers, real checker verdicts and
real test results, so a visitor sees the system's own output without spending
any Gemini quota.

    python -m demo.build_showcase            # checker, results; keeps the recorded answers
    python -m demo.build_showcase --answers  # also asks Gemini the hero questions again

Fabricated notes only. tests/test_showcase.py fails when the recorded verdicts
no longer match the code.
"""
import json
import os
import sys

from agent.evidence import trace
from agent.reflection import local_reflect
from core.note_view import NoteView
from demo import runtime

PATH = os.path.join('static', 'data', 'showcase.json')

HERO = [
    ('What dose of furosemide did the heart failure patient go home on?', 'What dose of furosemide?'),
    ('What work does the 52 year old with the leg infection do?', 'What does the patient do for work?'),
    ('What was the ferritin level of the patient with the stomach bleed?', 'What was the ferritin level?'),
]

# Section 4: one true sentence, and the ways a visitor can tamper with it:
# (label, sentence, the words that changed, what the page says about it).
CHECKER_NOTE = '29000002'
CHECKER = [
    ('The dose', 'Discharged on furosemide 60 mg PO daily.', [
        ('60 mg', None, '', 'True, so it goes out.'),
        ('80 mg', 'Discharged on furosemide 80 mg PO daily.', '80 mg', "80 mg isn't in this folder."),
        ('40 mg', 'Discharged on furosemide 40 mg PO daily.', '40 mg',
         'The note does say 40 mg, but that was the dose before admission.'),
    ]),
    ('The drug', 'Discharged on apixaban 5 mg PO BID.', [
        ('Apixaban', None, '', 'True, so it goes out.'),
        ('Warfarin', 'Discharged on warfarin 5 mg PO BID.', 'warfarin', "Warfarin isn't in this folder."),
        ('Both', 'Discharged on apixaban and warfarin 5 mg PO BID.', 'and warfarin', 'Only one of those two drugs is in the note.'),
    ]),
    ('The "no"', 'The patient had no chest pain and no fevers.', [
        ('Leave it in', None, '', 'True, so it goes out.'),
        ('Take it out', 'The patient had chest pain and fevers.', 'chest pain and fevers', 'The note says there was no chest pain.'),
    ]),
    ('One word', 'Discharge condition was improved and euvolemic.', [
        ('Improved', None, '', 'True, so it goes out.'),
        ('Worsened', 'Discharge condition was worsened and euvolemic.', 'worsened', 'The note says the opposite.'),
    ]),
    ('The date', 'Follow up with cardiology in 2 weeks.', [
        ('2 weeks', None, '', 'True, so it goes out.'),
        ('2 days', 'Follow up with cardiology in 2 days.', '2 days', 'It finds the 2 and misses that the note says weeks.'),
        ('5 weeks', 'Follow up with cardiology in 5 weeks.', '5 weeks', 'Nothing in this folder says 5 weeks.'),
    ]),
]

RESULTS = 'evals/runs/demo/public_records_demo_holdout3.jsonl'
OLD_RESULTS = 'evals/runs/demo/public_records_old_holdout3.jsonl'


# The question that names nobody, for section 2.
VAGUE = 'What medications did the patient go home on?'


def excerpt(note, marks, section=None):
    """The section the marks are in (or the named one), cut into
    [text, highlighted] pieces for the template."""
    wanted = [s for s in note if (s['chunk_idx'] == marks[0]['chunk_idx'] if marks else s['section'] == section)][0]
    parts, at, text = [], 0, wanted['text']
    for mark in sorted((m for m in marks if m['chunk_idx'] == wanted['chunk_idx']), key=lambda m: m['start']):
        start, end = mark['start'] - wanted['offset'], mark['end'] - wanted['offset']
        parts += [[text[at:start], False], [text[start:end], True]]
        at = end
    parts.append([text[at:], False])
    # Long prose starts at the sentence before the highlight.
    if len(text) > 200 and '\n' not in text and len(parts) > 1 and '. ' in parts[0][0][:-2]:
        parts[0][0] = '... ' + parts[0][0].rsplit('. ', 2)[-2] + '. '
    return {'section': wanted['section'], 'parts': [p for p in parts if p[0]]}


def checker(view):
    """Each version of each sentence with the verdict of the rules the public
    site runs, against that patient's whole note."""
    passages = [p for p in runtime.passages() if str(p['hadm_id']) == CHECKER_NOTE]
    note, out = view.note(CHECKER_NOTE)['sections'], []
    for key, original, options in CHECKER:
        home = excerpt(note, trace(original, passages)[0]['marks'])['section']
        out.append({'name': key, 'options': [
            {'label': label, 'text': (text or original).partition(changed) if changed else (original, '', ''), 'true': text is None, 'why': why,
             'passes': bool(local_reflect(text or original, passages)['supported']),
             'note': excerpt(note, trace(text or original, passages)[0]['marks'], home)}
            for label, text, changed, why in options]})
    return out


def answers(view):
    out = []
    for question, short in HERO:
        result = runtime.run_turn(question)
        if result['degraded']:
            raise SystemExit('Gemini is unavailable, so there is no real answer to record.')
        note = view.note(result['note_id'])['sections']
        section = {s['chunk_idx']: s['section'] for s in note}
        marks = [m for e in trace(result['final_answer'], result['citations']) for m in e['marks']]
        out.append({'question': question, 'short': short, 'answer': result['final_answer'], 'note_id': str(result['note_id']),
                    'read': [section[c['chunk_idx']] for c in result['citations']],
                    'found': excerpt(note, marks) if marks else None})
    return out


def results():
    """The third question set, answered once by the public version and once by
    the version before it (commit 74e6943)."""
    with open('evals/golden/demo_holdout3.jsonl', encoding='utf-8') as f:
        questions = {q['id']: q for q in map(json.loads, f)}
    with open(OLD_RESULTS, encoding='utf-8') as f:
        before = {r['id']: r['correct'] for r in map(json.loads, f)}
    with open(RESULTS, encoding='utf-8') as f:
        return [{'question': questions[r['id']]['question'], 'kind': r['behavior'], 'right': r['correct'], 'before': before[r['id']],
                 'answer': r['answer']} for r in map(json.loads, f)]


def build(record_answers=False):
    saved = {}
    if os.path.exists(PATH):
        with open(PATH, encoding='utf-8') as f:
            saved = json.load(f)
    view = NoteView(runtime.passages())
    recorded = answers(view) if record_answers else saved['answers']
    for answer in recorded:
        if not answer['found'] or answer.get('refused'):   # nothing to highlight: show where a lab would be
            answer['refused'] = True
            answer['found'] = excerpt(view.note(answer['note_id'])['sections'], [], 'Pertinent Results')
    folders = view.folders()
    for folder in folders:
        note = {s['section']: s['text'] for s in view.note(folder['note_id'])['sections']}
        folder['medications'] = note['Discharge Medications']
    return {
        'folders': folders, 'answers': recorded, 'checker': checker(view),
        'vague': {'question': VAGUE, 'answer': runtime.run_turn(VAGUE)['final_answer']},
        'results': results() if os.path.exists(RESULTS) else saved['results'],
    }


if __name__ == '__main__':
    data = build('--answers' in sys.argv[1:])
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print(f'Wrote {PATH}.')
