"""Gemini calls for orchestration only: tool routing, clarification phrasing,
and an optional structural check on the local model's draft answer.

Questions and drafts can carry facts from a note, and the MIMIC data use
agreement forbids sending those to an outside service
(https://physionet.org/news/post/llm-responsible-use/). So every call here is
off until allow_for_corpus() has seen that the loaded index holds nothing but
the fabricated demo notes. A key alone never switches it on.

When Gemini is off or fails, every function returns None and callers use a
local rule instead.
"""
import json
import logging
import threading
from google import genai
from google.genai import types
import config
from demo.notes import DEMO_NOTES

log = logging.getLogger(__name__)

_FABRICATED = {str(note['hadm_id']) for note in DEMO_NOTES}
_corpus_is_fabricated = False
_client = None
_client_checked = False
_client_lock = threading.Lock()
_TIMEOUT_MS = config.GEMINI_TIMEOUT_SECONDS * 1000


def allow_for_corpus(provenance):
    """Permit Gemini only when every indexed passage is from a demo note."""
    global _corpus_is_fabricated
    _corpus_is_fabricated = bool(provenance) and all(str(p['hadm_id']) in _FABRICATED for p in provenance)
    if config.GEMINI_API_KEY and not _corpus_is_fabricated:
        log.warning('GEMINI_API_KEY is set but the index is not the fabricated demo notes: Gemini stays off.')


def enabled():
    return _corpus_is_fabricated and bool(config.GEMINI_API_KEY)


def get_client():
    global _client, _client_checked
    if not _corpus_is_fabricated:
        return None
    if _client_checked:
        return _client
    # Connecting takes about a second. Whoever asks meanwhile waits for it.
    with _client_lock:
        if not _client_checked:
            if config.GEMINI_API_KEY:
                _client = genai.Client(api_key=config.GEMINI_API_KEY)
            _client_checked = True
    return _client


ROUTE_SCHEMA = {
    "type": "object",
    "properties": {
        "route": {"type": "string", "enum": ["retrieve", "dosage", "clarify", "direct"]},
        "drug_name": {"type": "string", "nullable": True},
        "clarification_question": {"type": "string", "nullable": True},
    },
    "required": ["route"],
}

ROUTE_SYSTEM_PROMPT = """You route questions for a clinical assistant to one of four tools. \
You see the user's question and their previous questions. Choose exactly one route:

- "retrieve": the question asks about a specific patient's clinical note/discharge summary \
  (diagnosis, medications, history, labs, vitals, follow-up, etc).
- "dosage": the question asks about a drug's dosage, contraindications, or warnings in \
  general (not about a specific patient's note). Also extract the drug name into drug_name.
- "clarify": the question is too ambiguous or underspecified to route confidently (e.g. \
  missing a drug name for a dosage question, or too vague to know what's being asked). \
  Write a short, specific clarification_question.
- "direct": a meta/chit-chat question about the assistant itself, not requiring any tool.

Respond only with the JSON schema provided."""


def gemini_route(question: str, earlier_questions: list[str] | None = None) -> dict | None:
    client = get_client()
    if client is None:
        return None
    contents = [f'user: {q}' for q in (earlier_questions or [])[-3:]]
    contents.append(f"user: {question}")
    try:
        resp = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents="\n".join(contents),
            config=types.GenerateContentConfig(
                system_instruction=ROUTE_SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_schema=ROUTE_SCHEMA,
                http_options=types.HttpOptions(timeout=_TIMEOUT_MS),
            ),
        )
        return json.loads(resp.text)
    except Exception as exc:
        log.warning('Gemini call failed: %s', type(exc).__name__)
        return None


def gemini_clarify(question: str, reason: str = "") -> str | None:
    client = get_client()
    if client is None:
        return None
    prompt = (
        "Write one short, specific clarifying question (one sentence) to ask the user so a "
        "clinical assistant can answer their request. Do not answer the question yourself.\n\n"
        f"User's message: {question}\n"
        f"Why it's ambiguous: {reason or 'not specified'}"
    )
    try:
        resp = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                http_options=types.HttpOptions(timeout=_TIMEOUT_MS),
            ),
        )
        return resp.text.strip()
    except Exception as exc:
        log.warning('Gemini call failed: %s', type(exc).__name__)
        return None


STRUCTURE_SCHEMA = {
    "type": "object",
    "properties": {
        "well_formed": {"type": "boolean"},
        "note": {"type": "string"},
    },
    "required": ["well_formed"],
}


def gemini_reflect_structure(question: str, draft_answer: str) -> dict | None:
    """Structural quality check only -- never receives retrieved chunks, only
    the question and the model's own draft answer. This is advisory, not the
    faithfulness gate (that's the local reflect_node check)."""
    client = get_client()
    if client is None:
        return None
    prompt = (
        "You are reviewing an AI-generated draft answer for structural quality only -- "
        "not for factual accuracy (you cannot verify facts, you don't have the source). "
        "Check: does it actually address the question, is it internally consistent, "
        "does it avoid overconfident absolute claims where hedging would be appropriate.\n\n"
        f"Question: {question}\n"
        f"Draft answer: {draft_answer}"
    )
    try:
        resp = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=STRUCTURE_SCHEMA,
                http_options=types.HttpOptions(timeout=_TIMEOUT_MS),
            ),
        )
        return json.loads(resp.text)
    except Exception as exc:
        log.warning('Gemini call failed: %s', type(exc).__name__)
        return None
