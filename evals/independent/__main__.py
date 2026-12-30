"""The independent test: questions written by people outside the project.

    python -m evals.independent pack                  # rebuild pack/ from the ten made-up notes
    python -m evals.independent check FORM.csv ...    # is each form complete and new?
    python -m evals.independent lock FORM.csv ...     # freeze the questions before anything is scored
    python -m evals.independent ask --version public  # one answer per question, once; or --version local
    python -m evals.independent sheets                # one marking sheet per writer, versions hidden
    python -m evals.independent report SHEET.csv ...  # count the marks

The rules it enforces are in PLAN.md. Fabricated notes only.
"""
import argparse
import csv
import difflib
import glob
import hashlib
import html
import json
import os
import random
import re
import sys
import time

from demo.notes import DEMO_NOTES, FOLDER_LABELS
from evals.golden import GOLDEN_DIR, load_questions, normalise
from evals.metrics import wilson_ci

HERE = os.path.dirname(os.path.abspath(__file__))
PACK = os.path.join(HERE, 'pack')
LOCKED, LOCK = os.path.join(HERE, 'questions.jsonl'), os.path.join(HERE, 'lock.json')
GROUPS = ('medical', 'everyday')
VERSIONS = ('public', 'local')
PER_GROUP = 20
COLUMNS = ['writer', 'group', 'patient', 'question', 'right_answer', 'where_in_note', 'not_in_note']
SHEET = ['code', 'patient', 'question', 'your_right_answer', 'answer_given', 'mark', 'clear']
MARKS = ('right', 'partly', 'wrong')
SAME = .85   # two questions this alike count as the same one


def patients():
    """{what a form may say: admission}, such as "68 pneumonia"."""
    ages = {n['hadm_id']: re.search(r'\b(\d+) year old', n['text']).group(1) for n in DEMO_NOTES}
    plain = lambda label: label if label.split()[0].isupper() else label[0].lower() + label[1:]
    return {f'{ages[i]} {plain(label)}': i for i, label in FOLDER_LABELS.items()}


# --- the pack ------------------------------------------------------------

STYLE = ('body{font:17px/1.55 Georgia,serif;max-width:44rem;margin:2rem auto;padding:0 1rem;color:#17212b}'
         'h1,h2{line-height:1.2}article{break-before:page;border-top:1px solid #aaa;margin-top:2rem}'
         'h3{margin:1rem 0 .1rem;font-size:1rem}p{margin:.2rem 0 .7rem;white-space:pre-line}'
         'table{border-collapse:collapse}td,th{border:1px solid #aaa;padding:.35rem .5rem;text-align:left;vertical-align:top}')
WHO = {
    'medical': ('For medical staff',
                'Ask the way you would at work, when you need something from a discharge note and are short of time. '
                'Shorthand is fine if you would really use it.'),
    'everyday': ('For everyone else',
                 "Imagine this is your relative's note and you want to understand what happened and what comes next. "
                 'Use your own words. You do not need any medical knowledge, and there is no need to look terms up.'),
}


def page(title, body):
    return f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{title}</title><style>{STYLE}</style></head>\n<body>\n<h1>{title}</h1>\n{body}\n</body></html>\n'


def instructions(group):
    title, voice = WHO[group]
    rows = ''.join(f'<li>{name}</li>' for name in patients())
    return page(f'Write {PER_GROUP} questions. {title}', f'''
<p>Thank you for helping. A small personal project answers questions about hospital discharge notes, and it needs questions from people who did not build it. It takes about an hour. The ten notes are made up: no real patient is in them.</p>
<h2>What to do</h2>
<ol>
<li>Read <b>notes.html</b>. Please do not open the project's website or code first, and do not ask an AI to write the questions. Seeing how it answers would change what you ask.</li>
<li>{voice}</li>
<li>Write {PER_GROUP} questions in <b>form.csv</b>, which opens in Excel. Use at least six different patients.</li>
<li>Make about four of them things the note does <b>not</b> say, but that someone might fairly ask.</li>
<li>For each question, write the right answer from the note in your own words. A few words are enough.</li>
<li>Later you will get the answers it gave and mark each one.</li>
</ol>
<h2>The columns</h2>
<table>
<tr><th>writer</th><td>A nickname or initials. Please leave out your full name and any contact details.</td></tr>
<tr><th>group</th><td>{group}</td></tr>
<tr><th>patient</th><td>Copied from the list below</td></tr>
<tr><th>question</th><td>What you would ask</td></tr>
<tr><th>right_answer</th><td>What the note says</td></tr>
<tr><th>where_in_note</th><td>The heading it is under</td></tr>
<tr><th>not_in_note</th><td>yes, if the note does not say. Leave the two columns before it empty then.</td></tr>
</table>
<h2>The patients</h2>
<ul>{rows}</ul>
<p>Never write anything about a real patient.</p>''')


def build_pack():
    os.makedirs(PACK, exist_ok=True)
    names = {i: name for name, i in patients().items()}
    body = '<p>These patients do not exist. The notes were written for this project.</p>'
    for note in DEMO_NOTES:
        body += f'<article><h2>{html.escape(names[note["hadm_id"]])}</h2>'
        for part in note['text'].strip().split('\n\n'):
            head, _, text = part.partition(':\n')
            body += f'<h3>{html.escape(head)}</h3><p>{html.escape(text)}</p>' if text else f'<p>{html.escape(part)}</p>'
        body += '</article>\n'
    files = {'notes.html': page('Ten made-up discharge notes', body),
             **{f'instructions-{g}.html': instructions(g) for g in GROUPS}}
    for name, text in files.items():
        with open(os.path.join(PACK, name), 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
    write_csv(os.path.join(PACK, 'form.csv'), COLUMNS, [])
    print(f'Wrote {len(files) + 1} files to {os.path.relpath(PACK)}.')
    return 0


# --- the forms -----------------------------------------------------------

def write_csv(path, columns, rows):
    # A cell starting with = + - @ would run as a formula in Excel.
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in '=+-@' else v
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:   # Excel needs the mark to read accents
        out = csv.DictWriter(f, columns)
        out.writeheader()
        out.writerows({k: safe(v) for k, v in row.items()} for row in rows)


def read_csv(path):
    raw = open(path, 'rb').read()
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp1252')   # how Excel on Windows may save it
    first = text.split('\n', 1)[0]
    rows = csv.DictReader(text.splitlines(keepends=True), delimiter=';' if first.count(';') > first.count(',') else ',')
    return [{(k or '').strip(): (v or '').strip() for k, v in row.items() if isinstance(v, (str, type(None)))}
            for row in rows if any(isinstance(v, str) and v.strip() for v in row.values())]


def known_questions():
    return [q['question'] for path in glob.glob(os.path.join(GOLDEN_DIR, '*.jsonl'))
            if '.local.' not in path and 'template' not in path for q in load_questions(path)]


def check_forms(paths):
    """(questions, problems). Problems name the file and row."""
    who, found, problems = {normalise(name): i for name, i in patients().items()}, [], []
    known = [normalise(q) for q in known_questions()]
    for path in paths:
        rows = read_csv(path)
        name = os.path.basename(path)
        missing = [c for c in COLUMNS if rows and c not in rows[0]]
        if missing or not rows:
            problems.append(f'{name}: ' + (f'missing columns {", ".join(missing)}' if missing else 'no questions'))
            continue
        for n, row in enumerate(rows, 2):
            say = lambda text: problems.append(f'{name} row {n}: {text}')
            absent = row['not_in_note'].lower() in ('yes', 'y', 'true', '1')
            if row['group'].lower() not in GROUPS:
                say('group must be medical or everyday')
            if normalise(row['patient']) not in who:
                say(f'patient {row["patient"]!r} is not on the list')
            if not row['writer']:
                say('no writer')
            if not row['question']:
                say('no question')
                continue
            if not absent and not row['right_answer']:
                say('no right answer, and not_in_note is not "yes"')
            text = normalise(row['question'])
            if any(difflib.SequenceMatcher(None, text, k).ratio() >= SAME for k in known):
                say('too close to a question the project already uses')
            if any(difflib.SequenceMatcher(None, text, normalise(q['question'])).ratio() >= SAME
                   and normalise(q['patient']) == normalise(row['patient']) for q in found):
                say('repeats another question about the same patient')
            found.append({'writer': row['writer'], 'group': row['group'].lower(), 'patient': ' '.join(row['patient'].split()),
                          'note_id': str(who.get(normalise(row['patient']), '')), 'question': row['question'],
                          'right_answer': '' if absent else row['right_answer'], 'where_in_note': row['where_in_note'],
                          'not_in_note': absent})
    return found, problems


def report_check(paths):
    found, problems = check_forms(paths)
    print('\n'.join(problems))
    print(f'{len(found)} questions: ' + ', '.join(f'{sum(q["group"] == g for q in found)} {g}' for g in GROUPS)
          + f'. {len(problems)} problems.')
    return found, problems


# --- locking, asking, marking --------------------------------------------

def digest(path):
    return hashlib.sha256(open(path, 'rb').read().replace(b'\r\n', b'\n')).hexdigest()


def lock(paths):
    if os.path.exists(LOCK):
        sys.exit('The questions are already locked. They cannot be changed once locked.')
    found, problems = report_check(paths)
    if problems:
        sys.exit('Nothing locked. Ask the writer to correct the form; do not correct a question yourself.')
    for group in GROUPS:
        if sum(q['group'] == group for q in found) != PER_GROUP:
            sys.exit(f'Nothing locked. The plan needs exactly {PER_GROUP} {group} questions.')
    with open(LOCKED, 'w', encoding='utf-8', newline='\n') as f:
        f.writelines(json.dumps({'id': f'i{n:03d}', **q}, ensure_ascii=False) + '\n' for n, q in enumerate(found, 1))
    with open(LOCK, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'sha256': digest(LOCKED), 'questions': len(found), 'locked_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}, f, indent=2)
    print('Locked. Commit questions.jsonl and lock.json before asking anything.')
    return 0


def locked_questions():
    if not os.path.exists(LOCK):
        sys.exit('Lock the questions first.')
    if digest(LOCKED) != json.load(open(LOCK, encoding='utf-8'))['sha256']:
        sys.exit('questions.jsonl was changed after it was locked.')
    return load_questions(LOCKED)


def answers_path(version):
    return os.path.join(HERE, f'answers-{version}.jsonl')


def public_runner():
    import config
    from demo import runtime
    if not config.GEMINI_API_KEY:
        sys.exit('GEMINI_API_KEY is not set, so the public version cannot answer.')

    def run(question, note_id):
        result = runtime.run_turn(question, note_id=note_id)
        # A busy service is not an answer. The question stays open for the next run.
        return None if result.get('degraded') else result['final_answer']
    return run, 5.0


def local_runner():
    import faiss
    from sentence_transformers import SentenceTransformer

    import config
    from agent.graph import build_graph, new_turn
    from core.generation import load_generator
    from evals.corpus import load_corpus
    from evals.run_generation_eval import offline_agent_patches
    offline_agent_patches()
    corpus = load_corpus('demo')
    index = faiss.read_index(os.path.join(corpus.output_dir, 'faiss_index.index'))
    graph = build_graph(SentenceTransformer(config.EMBEDDING_MODEL), index, corpus.main_chunks,
                        corpus.main_provenance, load_generator(), corpus.short)
    return (lambda question, note_id: graph.invoke(new_turn(question, note_id=note_id)).get('final_answer')), 0


def ask(version, runner=None):
    """Each question is answered once. A run that was cut short goes on where
    it stopped and never repeats an answer."""
    questions, path = locked_questions(), answers_path(version)
    done = {a['id'] for a in load_questions(path)} if os.path.exists(path) else set()
    left = [q for q in questions if q['id'] not in done]
    if not left:
        sys.exit(f'The {version} version has answered every question. The plan allows one answer each.')
    run, pause = runner or {'public': public_runner, 'local': local_runner}[version]()
    waiting = 0
    for q in left:
        answer = run(q['question'], q['note_id'])
        if answer is None:
            waiting += 1
        else:
            with open(path, 'a', encoding='utf-8', newline='\n') as f:
                f.write(json.dumps({'id': q['id'], 'answer': answer}, ensure_ascii=False) + '\n')
        time.sleep(pause)
    print(f'{len(left) - waiting} answered, {waiting} still waiting because the service was busy.')
    return 0


def sheet_rows(questions, answers, seed):
    """Every answer from every version, shuffled. The code hides the version."""
    rows, key = [], {}
    for version, given in answers.items():
        for q in questions:
            code = hashlib.sha256(f'{seed}{version}{q["id"]}'.encode()).hexdigest()[:8]
            key[code] = {'id': q['id'], 'version': version, 'group': q['group'], 'not_in_note': q['not_in_note']}
            rows.append({'code': code, 'patient': q['patient'], 'question': q['question'],
                         'your_right_answer': q['right_answer'] or "The note doesn't say", 'answer_given': given[q['id']],
                         'mark': '', 'clear': '', 'writer': q['writer']})
    random.Random(seed).shuffle(rows)
    return rows, key


def sheets():
    questions = locked_questions()
    answers = {v: {a['id']: a['answer'] for a in load_questions(answers_path(v))} for v in VERSIONS if os.path.exists(answers_path(v))}
    for version, given in answers.items():
        if len(given) != len(questions):
            sys.exit(f'The {version} version has answered {len(given)} of {len(questions)} questions. Finish that first.')
    if not answers:
        sys.exit('No answers yet.')
    rows, key = sheet_rows(questions, answers, digest(LOCKED))
    out = os.path.join('evals', 'runs', 'independent')
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'key.json'), 'w', encoding='utf-8') as f:
        json.dump(key, f, indent=1)
    writers = sorted({r['writer'] for r in rows})
    for n, writer in enumerate(writers, 1):
        write_csv(os.path.join(out, f'marking-{n}.csv'), SHEET, [{k: r[k] for k in SHEET} for r in rows if r['writer'] == writer])
    print(f'{len(writers)} marking sheets in {out}. Send each writer their own, and keep key.json to yourself.')
    return 0


def count_marks(rows, key):
    """{(version, group): {'right', 'partly', 'wrong', 'clear', 'n'}}"""
    counts, seen = {}, set()
    for row in rows:
        code, mark = row['code'].lstrip("'"), row['mark'].lower()
        if code not in key or code in seen:
            sys.exit(f'{code}: not on the marking sheets, or marked twice.')
        if mark not in MARKS or row['clear'].lower() not in ('yes', 'no'):
            sys.exit(f'{code}: mark must be right, partly or wrong, and clear must be yes or no.')
        seen.add(code)
        cell = counts.setdefault((key[code]['version'], key[code]['group']), dict.fromkeys((*MARKS, 'clear', 'n'), 0))
        cell[mark] += 1
        cell['clear'] += row['clear'].lower() == 'yes'
        cell['n'] += 1
    if seen != set(key):
        sys.exit(f'{len(set(key) - seen)} answers have no mark. The plan counts every one.')
    return counts


def report(paths):
    with open(os.path.join('evals', 'runs', 'independent', 'key.json'), encoding='utf-8') as f:
        key = json.load(f)
    counts = count_marks([row for path in paths for row in read_csv(path)], key)
    for (version, group), c in sorted(counts.items()):
        _, low, high = wilson_ci(c['right'], c['n'])
        print(f'{version:7} {group:9} right {c["right"]}/{c["n"]} ({low:.0%} to {high:.0%}), partly {c["partly"]}, '
              f'wrong {c["wrong"]}, clear {c["clear"]}/{c["n"]}')
    with open(os.path.join(HERE, 'results.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump([{'version': v, 'group': g, **c} for (v, g), c in sorted(counts.items())], f, indent=2)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m evals.independent', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=['pack', 'check', 'lock', 'ask', 'sheets', 'report'])
    parser.add_argument('files', nargs='*')
    parser.add_argument('--version', choices=VERSIONS)
    args = parser.parse_args(argv)
    if args.step in ('check', 'lock', 'report') and not args.files:
        parser.error(f'{args.step} needs at least one file')
    if args.step == 'ask' and not args.version:
        parser.error('ask needs --version public or --version local')
    if args.step == 'check':
        return 1 if report_check(args.files)[1] else 0
    return {'pack': build_pack, 'sheets': sheets, 'lock': lambda: lock(args.files), 'ask': lambda: ask(args.version),
            'report': lambda: report(args.files)}[args.step]()


if __name__ == '__main__':
    sys.exit(main())
