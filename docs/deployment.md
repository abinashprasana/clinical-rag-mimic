# ☁️ Demo mode and deployment

[← Back to the README](../README.md)

## 🧪 Demo mode: ten made-up notes

The DUA above is a real constraint on public deployment, not just on this repository: it requires "I will not share access to PhysioNet restricted data with anyone else," and a live app that returns excerpts from real discharge notes to anonymous visitors would do exactly that, regardless of how the underlying files are stored. So a public-facing deployment (a shared demo link, a portfolio project) needs a dataset that was never restricted in the first place.

`demo/notes.py` holds ten fully fabricated discharge notes. No real patient, no real admission, every vital, lab, and diagnosis was invented for this project, written in the same section-header format MIMIC-IV-Note uses, so the existing chunking/embedding/retrieval/generation pipeline treats them identically to real notes. `demo/build_index.py` runs them through that same pipeline into `outputs_demo/`, a separate, git-safe directory from the real `outputs/` (which must never be committed).

To reuse this if you fork or extend the project:

```bash
# Build the demo index once, or after editing demo/notes.py
python -m demo.build_index

# Point the app at it (in .env, or as platform environment variables on deploy)
OUTPUT_DIR=outputs_demo/
DATASET_LABEL=Synthetic demo (fabricated notes; no patient data; real MIMIC-IV-Note data requires credentialed PhysioNet access)

# Optional: measure the demo's own accuracy the same way the real one is measured
python -m demo.evaluate

# For the public Vercel deployment specifically (described under "Public deployment"): also precompute
# Gemini embeddings for the same chunks, once or after editing the notes
python -m demo.build_gemini_embeddings
```

## ☁️ Public deployment on Vercel

Live at **[clinical-rag-mimic-ecvl.vercel.app](https://clinical-rag-mimic-ecvl.vercel.app/)**.

The live public demo deployed on Vercel doesn't load SentenceTransformers/FAISS/FLAN-T5 in-process the way the local pipeline does. `requirements.txt` (the public runtime's dependency list) is small deliberately, since those packages together pull in several hundred megabytes of model weights that exceed Vercel's serverless function size limit. But it still runs real retrieval-augmented generation, not a stand-in: `demo/runtime.py` gets the same two model calls (embed the question, generate the answer) from Google's Gemini API instead of loading the models locally, so the deployed function stays small while doing genuine RAG.

Concretely, `demo/runtime.py`:
- Embeds the incoming question via Gemini's `gemini-embedding-001` and matches it against `outputs_demo/gemini_chunk_embeddings.pkl`, precomputed embeddings for the exact same 101 chunks (`outputs_demo/chunks_data.pkl`) and 59 short sections the local pipeline retrieves against, re-ranked with the same header-relevance boost `core/retrieval.py` uses for the real dataset.
- Generates the answer with Gemini (`gemini-3.5-flash-lite`, a separate model from `GEMINI_MODEL`) from the retrieved passages, using a similar system prompt to the local FLAN-T5 pipeline. This is deliberately not the same model the local app uses for routing/reflection: that model's free tier caps `generateContent` at only 20 requests/day, discovered by hitting that exact limit during development, which is nowhere near enough for a public demo answering anonymous visitors. This model's free tier allows 500 requests a day on a separate quota. The version is pinned, because Google moves the `-latest` alias to new models.
- Runs that generated answer through the same rules the local pipeline uses (`agent/reflection.py`), with one stricter attempt if it fails. An answer that still fails is replaced by the closest passage, labelled as such and with no check result.
- Shares the local agent's choice of patient (`core/notes.py`) and its split between recorded doses and general dosing questions (`core/questions.py`). A general dosing question gets a fixed notice, because there is no FDA lookup here. It keeps no conversation on the server. A follow-up names the patient again or comes with the open folder's `note_id`, which the workspace sends. If the question describes a different patient from that folder, it asks which one is meant.
- Falls back to keyword matching inside the same patient's note if `GEMINI_API_KEY` isn't configured or a Gemini call fails. The response then carries `degraded: true`, and the log records the type of failure without the question.
- Gives each answer 25 seconds in total, under Vercel's 30 second limit, accepts at most 64 KB per request, and allows one address 20 questions in 10 minutes per running instance.

**Set the real rate limit in Vercel.** Vercel can run several instances, so the limit in the code is only a backstop. The live site has had this rule since 30 December 2026. A copy of the project needs its own. The Gemini model's free tier allows 500 answers a day, which one script could use up. In the project's dashboard open **Firewall → Configure → New Rule**: if *Request Path* equals `/ask`, then *Rate Limit*, fixed window, 600 seconds, 20 requests, keyed by IP, action 429. Save it, then choose **Review Changes → Publish**: a saved rule does nothing until it's published. Vercel counts separately in each region, so someone using several regions gets more than 20. The Hobby plan includes one such rule ([Vercel documentation](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting)).

`python -m demo.evaluate_public` runs the same 10-question keyword-hit check against this pipeline. Its result is reported as a raw count, not a percentage, and deliberately not placed in the accuracy tables: a bare "100%" sitting next to the real dataset's 70% and the local synthetic demo's 80% would misleadingly read as "the deployed demo beats the real research pipeline," when all three numbers are actually the same small 10-question smoke test, not a benchmark that scales to general reliability.

| Metric | Public Vercel demo (Gemini-backed RAG) |
|---|---|
| Canonical checks passed | 10/10 (not a benchmark; see note above; the held-out results are in the [evaluation](evaluation.md)) |
| Mean Latency | ~1.5s per question |
