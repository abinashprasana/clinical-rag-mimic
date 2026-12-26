"""Would a small fact-checking model improve the faithfulness check?

    python -m evals.tune_verifier rules
    python -m evals.tune_verifier hhem
    python -m evals.tune_verifier minicheck flip_word insert_fact   # some corruptions only

Source answers are saved drafts to the dev questions (evals/runs/demo) that the
keyword scorer marks correct and the rule based check passes. A useful model
keeps those and rejects the corrupted copies evals/stress.py makes from them.
Both models run locally from the Hugging Face cache; HHEM's weights are loaded
into the stock T5 class, so none of its own code runs.

* hhem       vectara/hallucination_evaluation_model (HHEM-2.1-Open), 110M parameters
* minicheck  lytang/MiniCheck-RoBERTa-Large (Tang et al., EMNLP 2024), 355M parameters
"""
import glob
import json
import sys
import time

from agent.reflection import _split_claims, _without_markers, local_reflect
from evals.corpus import load_corpus
from evals.golden import GOLDEN_FILES, load_questions, select
from evals.run_generation_eval import is_correct
from evals.stress import CORRUPTIONS, corrupt

HHEM = ('vectara/hallucination_evaluation_model', 'de9a5e6ba9ba49531a022dba17e35ffeb2a6fad8')
MINICHECK = ('lytang/MiniCheck-RoBERTa-Large', '74c8919647e61ed0f71bc177d94f10930f090068')
THRESHOLDS = (0.05, 0.1, 0.2, 0.3, 0.5)
MAX_DRAFTS = 30


def load_hhem():
    import torch
    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file
    from transformers import AutoConfig, AutoTokenizer, T5ForTokenClassification
    weights = load_file(hf_hub_download(HHEM[0], 'model.safetensors', revision=HHEM[1], local_files_only=True))
    model = T5ForTokenClassification(AutoConfig.from_pretrained('google/flan-t5-base'))
    missing = model.load_state_dict({k.removeprefix('t5.'): v for k, v in weights.items()}, strict=False)
    assert not missing.unexpected_keys and all('embed_tokens' in k for k in missing.missing_keys), missing
    model.eval()
    tokenizer = AutoTokenizer.from_pretrained('google/flan-t5-base')
    prompt = '<pad> Determine if the hypothesis is true given the premise?\n\nPremise: {}\n\nHypothesis: {}'

    def score(passages, claims):
        batch = tokenizer([prompt.format(' '.join(passages), c) for c in claims], return_tensors='pt', padding=True)
        with torch.no_grad():
            return model(**batch).logits[:, 0, :].softmax(-1)[:, 1].tolist()
    return score


def load_minicheck():
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    model = AutoModelForSequenceClassification.from_pretrained(MINICHECK[0], revision=MINICHECK[1]).eval()
    tokenizer = AutoTokenizer.from_pretrained(MINICHECK[0], revision=MINICHECK[1])

    def score(passages, claims):
        out = []
        for claim in claims:
            batch = tokenizer(passages, [claim] * len(passages), return_tensors='pt', padding=True,
                              truncation='only_first', max_length=512)
            with torch.no_grad():
                out.append(max(model(**batch).logits.softmax(-1)[:, 1].tolist()))
        return out
    return score


def drafts():
    """(draft, passages of the note it is about), distinct, dev split only."""
    corpus = load_corpus('demo')
    dev = {q['id']: q for q in select(load_questions(GOLDEN_FILES['demo']), split='dev')
           if q['expected_behavior'] == 'answer'}
    seen, out = set(), []
    for path in sorted(glob.glob('evals/runs/demo/generation_records_demo*.jsonl')):
        for line in open(path, encoding='utf-8'):
            r = json.loads(line)
            q = dev.get(r['id'])
            draft = r.get('first_draft')
            if not q or not draft or draft in seen or not q['relevant'] \
                    or not is_correct(q, {**r, 'final_answer': draft, 'outcome': 'shown'}):
                continue
            note = q['relevant'][0]['note_id']
            passages = [corpus.chunks[i] for i in r['passages'] if corpus.keys[i][0] == note]
            if passages and local_reflect(draft, passages)['supported']:
                seen.add(draft)
                out.append((draft, passages))
    step = max(1, len(out) // MAX_DRAFTS)
    return out[::step][:MAX_DRAFTS]


def main(name, only=CORRUPTIONS):
    score = {'rules': None, 'hhem': load_hhem, 'minicheck': load_minicheck}[name]
    score = score and score()
    items = drafts()
    lowest, rules, took = {c: [] for c in ('original', *CORRUPTIONS)}, {c: [] for c in CORRUPTIONS}, []
    for draft, passages in items:
        for kind, text in {'original': draft, **corrupt(draft, ' '.join(passages))}.items():
            if kind != 'original' and kind not in only:
                continue
            rejected = kind != 'original' and local_reflect(text, passages)['supported'] is False
            if kind != 'original':
                rules[kind].append(rejected)
            if score and not rejected:   # the model is a second opinion: it only sees what the rules pass
                start = time.perf_counter()
                lowest[kind].append(min(score(passages, _split_claims(_without_markers(text)))))
                took.append(time.perf_counter() - start)
    print(f'{len(items)} correct dev drafts.')
    for kind in only:
        n, caught = len(rules[kind]), sum(rules[kind])
        extra = '' if not score else '  with model ' + '  '.join(
            f'@{t}: {caught + sum(s < t for s in lowest[kind])}' for t in THRESHOLDS)
        print(f'{kind:<24} rules {caught}/{n}{extra}')
    if score:
        print('correct answers wrongly rejected ' + '  '.join(
            f'@{t}: {sum(s < t for s in lowest["original"])}' for t in THRESHOLDS))
        took.sort()
        print(f'seconds per answer: median {took[len(took) // 2]:.2f}, slowest {took[-1]:.2f}')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:] or CORRUPTIONS)
