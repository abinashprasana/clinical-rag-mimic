"""The outside writers' test: forms, the lock, one answer each, hidden versions."""
import csv
import json
import os

import pytest

from evals.independent import __main__ as tool

TOPICS = ['bed number', 'favourite meal', 'visitor', 'ward colour', 'window view', 'parking space', 'locker key', 'radio station',
          'slippers', 'birthday cake', 'nurse on nights', 'bus home', 'walking stick', 'library book', 'garden plans', 'dog walker',
          'phone charger', 'crossword', 'reading glasses', 'football team']


def form(path, group, writer, change=None):
    who = list(tool.patients())
    rows = [dict(writer=writer, group=group, patient=who[n % 10], where_in_note='Social History', not_in_note='',
                 right_answer='x', question=(f'Tell me about the {t}, {group}' if group == 'medical' else f'{t}: anything written? ({group})'))
            for n, t in enumerate(TOPICS)]
    rows[0].update(change or {})
    with open(path, 'w', encoding='utf-8', newline='') as f:
        out = csv.DictWriter(f, tool.COLUMNS)
        out.writeheader()
        out.writerows(rows)
    return str(path)


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tool, 'HERE', str(tmp_path))
    monkeypatch.setattr(tool, 'LOCKED', str(tmp_path / 'questions.jsonl'))
    monkeypatch.setattr(tool, 'LOCK', str(tmp_path / 'lock.json'))
    monkeypatch.setattr(tool, 'known_questions', lambda: ['What was the potassium?'])
    monkeypatch.setattr(tool.time, 'sleep', lambda s: None)
    return tmp_path


def test_pack_matches_the_notes_and_shows_no_existing_question():
    pack = {name: open(os.path.join(tool.PACK, name), encoding='utf-8').read() for name in os.listdir(tool.PACK)}
    assert set(pack) == {'notes.html', 'form.csv', 'instructions-medical.html', 'instructions-everyday.html'}
    assert pack['notes.html'].count('<article>') == 10
    for group in tool.GROUPS:
        assert pack[f'instructions-{group}.html'] == tool.instructions(group)
        assert all(name in pack[f'instructions-{group}.html'] for name in tool.patients())
    text = ' '.join(pack.values()).lower()
    assert not [q for q in tool.known_questions() if q.endswith('?') and q.lower() in text]
    assert 'vercel' not in text and 'github' not in text


@pytest.mark.parametrize('change, problem', [
    ({'question': 'What was the potassium level?'}, 'already uses'),
    ({'patient': '99 nobody'}, 'not on the list'),
    ({'right_answer': ''}, 'no right answer'),
    ({'group': 'other'}, 'group must be'),
])
def test_forms_with_problems_are_not_locked(desk, change, problem):
    forms = [form(desk / 'a.csv', 'medical', 'A', change), form(desk / 'b.csv', 'everyday', 'B')]
    assert any(problem in p for p in tool.check_forms(forms)[1])
    with pytest.raises(SystemExit):
        tool.lock(forms)
    assert not (desk / 'lock.json').exists()


def test_excel_with_semicolons_and_windows_letters(desk):
    text = ';'.join(tool.COLUMNS) + '\nA;everyday;68 pneumonia;Did the café visit help?;yes;Plan;\n;;;;;;\n'
    (desk / 'c.csv').write_bytes(text.encode('cp1252'))
    found, problems = tool.check_forms([str(desk / 'c.csv')])
    assert not problems and found[0]['question'] == 'Did the café visit help?' and found[0]['note_id'] == '29000001'


def test_locked_once_answered_once_and_marked_blind(desk):
    forms = [form(desk / 'a.csv', 'medical', 'A'), form(desk / 'b.csv', 'everyday', 'B', {'not_in_note': 'yes', 'right_answer': ''})]
    tool.lock(forms)
    with pytest.raises(SystemExit):
        tool.lock(forms)

    asked, busy = [], {'left': 3}

    def run(question, note_id):
        asked.append(question)
        if busy['left']:
            busy['left'] -= 1
            return None
        return '=answer'
    tool.ask('public', (run, 0))
    with pytest.raises(SystemExit):
        tool.sheets()                      # three are still waiting
    tool.ask('public', (run, 0))
    assert len(asked) == 43                # only the three busy ones were asked again
    with pytest.raises(SystemExit):
        tool.ask('public', (run, 0))
    tool.ask('local', (lambda q, n: 'other', 0))
    tool.sheets()

    out = desk / 'evals' / 'runs' / 'independent'
    paths = sorted(str(p) for p in out.glob('marking-*.csv'))
    assert len(paths) == 2
    for path in paths:
        rows = tool.read_csv(path)
        assert len(rows) == 40 and list(rows[0]) == tool.SHEET
        assert 'public' not in open(path, encoding='utf-8-sig').read()
        assert {r['answer_given'] for r in rows} == {"'=answer", 'other'}   # never a formula in Excel
        for r in rows:
            r.update(mark='right' if r['answer_given'] == 'other' else 'partly', clear='yes')
        tool.write_csv(path, tool.SHEET, rows)
    with pytest.raises(SystemExit):
        tool.report(paths[:1])             # every answer has to be marked
    tool.report(paths)
    result = {(r['version'], r['group']): r for r in json.load(open(desk / 'results.json'))}
    assert result['local', 'medical']['right'] == 20 and result['public', 'everyday']['partly'] == 20


def test_questions_changed_after_locking_are_refused(desk):
    tool.lock([form(desk / 'a.csv', 'medical', 'A'), form(desk / 'b.csv', 'everyday', 'B')])
    path = desk / 'questions.jsonl'
    path.write_text(path.read_text(encoding='utf-8').replace('slippers', 'shoes'), encoding='utf-8')
    with pytest.raises(SystemExit, match='changed after'):
        tool.ask('public', (lambda q, n: 'x', 0))
