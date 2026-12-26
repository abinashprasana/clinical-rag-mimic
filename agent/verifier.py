"""A second opinion on what the rules in agent/reflection.py let through.

HHEM-2.1-Open (Vectara) is FLAN-T5-base trained to say whether a premise
supports a hypothesis. evals/tune_verifier.py chose it, and its threshold, on
the dev split: next to the rules it caught more broken answers (reversed words
above all) and rejected 1 of 30 correct ones. MiniCheck-RoBERTa-Large caught
more still, but rejected 5 to 7 of the 30 and was several times slower.

It runs on this machine. The weights are pinned and go into the stock T5
class, so no code from the model repository runs. It can only reject, never
approve what the rules rejected, and sentences quoted from the note skip it.
"""
import logging
import re
import threading

import config

log = logging.getLogger(__name__)

REPO, REVISION = 'vectara/hallucination_evaluation_model', 'de9a5e6ba9ba49531a022dba17e35ffeb2a6fad8'
FOUNDATION = 'google/flan-t5-base'
_PROMPT = '<pad> Determine if the hypothesis is true given the premise?\n\nPremise: {}\n\nHypothesis: {}'

_lock = threading.Lock()
_model = None


def load():
    """(tokenizer, model), or False when the weights cannot be loaded."""
    global _model
    if _model is None:
        try:
            from huggingface_hub import hf_hub_download
            from safetensors.torch import load_file
            from transformers import AutoConfig, AutoTokenizer, T5ForTokenClassification
            weights = load_file(hf_hub_download(REPO, 'model.safetensors', revision=REVISION))
            model = T5ForTokenClassification(AutoConfig.from_pretrained(FOUNDATION))
            keys = model.load_state_dict({k.removeprefix('t5.'): v for k, v in weights.items()}, strict=False)
            if keys.unexpected_keys or any('embed_tokens' not in k for k in keys.missing_keys):
                raise ValueError('weights do not fit the model')
            _model = (AutoTokenizer.from_pretrained(FOUNDATION), model.eval())
        except Exception as exc:
            log.warning('Verifier unavailable, using the rules alone: %s', type(exc).__name__)
            _model = False
    return _model


def support(passages, claims):
    """How far the passages support each claim, from 0 to 1, or None."""
    import torch
    with _lock:   # one tokenizer and model for every request thread
        loaded = load()
        if not loaded:
            return None
        tokenizer, model = loaded
        premise = ' '.join(passages)
        batch = tokenizer([_PROMPT.format(premise, c) for c in claims], return_tensors='pt', padding=True)
        with torch.no_grad():
            return model(**batch).logits[:, 0, :].softmax(-1)[:, 1].tolist()


def _plain(text):
    return ' '.join(re.findall(r'[a-z0-9.%/]+', text.lower())).rstrip('.')


def unsupported(claims, passages):
    """The claims the model rejects. Empty when it is off or unavailable."""
    if not config.VERIFIER_THRESHOLD:
        return []
    note = _plain(' '.join(passages))
    written = [c for c in claims if _plain(c) not in note]
    scores = support(passages, written) if written else None
    return [c for c, s in zip(written, scores or []) if s < config.VERIFIER_THRESHOLD]
