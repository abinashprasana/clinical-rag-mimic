<div align="center">

# 🏥 Clinical Evidence Assistant

**An agentic assistant that answers clinical questions from real hospital discharge notes, and traces every answer back to the passage it came from.**

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Flask](https://img.shields.io/badge/Flask-Dashboard-000000?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![FAISS](https://img.shields.io/badge/Vector%20Search-FAISS-6E56CF?style=for-the-badge)](https://faiss.ai/)
[![LangGraph](https://img.shields.io/badge/Agent-LangGraph-1C3C3C?style=for-the-badge)](https://langchain-ai.github.io/langgraph/)
[![Deployment](https://img.shields.io/badge/Deployment-Vercel-000000?style=for-the-badge&logo=vercel&logoColor=white)](https://clinical-rag-mimic-ecvl.vercel.app/)
[![Dataset](https://img.shields.io/badge/Data-MIMIC--IV-0078D4?style=for-the-badge)](https://physionet.org/content/mimic-iv-note/)
[![Status](https://img.shields.io/badge/Status-Completed-2ea44f?style=for-the-badge)](.)

<br/>

*MIMIC-IV-Note v2.2 · 331,793 discharge notes · Section-aware retrieval · Local FLAN-T5 generation · Answers checked against their sources before display*

</div>

---

## 🎬 Live Demo

[![Open Live App](https://img.shields.io/badge/Open%20Live%20App%20%F0%9F%9A%80-000000?style=for-the-badge&logo=vercel&logoColor=white)](https://clinical-rag-mimic-ecvl.vercel.app/)

Deployed on Vercel, no setup needed. Pick a folder, ask it something, and see the line of the note behind the answer. The test results are one click away.

> **What the live demo runs on.** The hosted app answers from **ten fabricated discharge notes**, never from MIMIC-IV-Note. The PhysioNet Data Use Agreement forbids sharing access to the restricted data, and a public site returning real note excerpts to anonymous visitors would do exactly that. It performs genuine retrieval-augmented generation over those fabricated notes through the Gemini API, with the same faithfulness check the local pipeline uses. See [Demo Mode](#-demo-mode-no-credentialed-access-required) for why, and [Public deployment](#public-deployment-vercel) for how.
>
> The **local** pipeline is the one that runs on real data, and it runs entirely on CPU with no data leaving the machine. Gemini is refused in code for any index that is not the ten fabricated notes, even with a key set (`agent/llm.py`). The one outside call left is a drug label lookup, which sends openFDA the drug's name and nothing else.

---

## 🎯 Why This Exists

**The problem.** A discharge note can run to thousands of words, and the one line you need (a discharge dose, a potassium value, why a drug was stopped) sits in one section of it. A general chatbot will answer that question fluently, but it won't show you where the answer came from, and when the note is silent it tends to fill the gap with something plausible.

**Who it's for.** People who pull facts out of clinical notes and then have to check them: clinical informatics researchers, chart reviewers, and anyone building question-answering over health records. It doesn't diagnose or suggest treatment.

**What people use today.** Keyword search in the record finds the word but leaves you to read around it. Pasting notes into a hosted chatbot gives you an answer with no trail back to the source, and with MIMIC-IV the data use agreement rules that out anyway. A basic RAG pipeline shows the passages it used, but it still displays whatever the model wrote, supported or not.

**What this does differently.** The answer has to pass a check before you see it. Every draft is compared against the retrieved passages, and one that does not hold up is replaced by a quote from the note or a refusal. Each answer comes from one patient's note: if the question does not say which patient, the assistant asks. General dosing questions go to the FDA label, while a dose recorded in a note is answered from that note. The data agreement shaped the deployment too: real notes never leave the local machine, and the public demo runs on ten notes I wrote myself.

## 🔎 System Scope

Clinical Evidence Assistant answers questions over real de-identified discharge notes from the MIMIC-IV dataset. Ask a plain-language clinical question and it retrieves the relevant sections, routes to the right tool (record lookup or an FDA label lookup), generates an answer locally, and checks that answer against the retrieved text before showing it. If the notes don't contain the answer, it says so instead of guessing.

The default restricted-data mode works entirely on CPU with no paid APIs and no data leaving the local machine.

The site opens on a landing page set in a 1920s clinic records room. It shows how a question is answered, with answers, checker verdicts and test results recorded from the system itself. `/room` is the workspace: ten folders, the whole note, and answers whose sentences lead to their exact lines in it. If a question describes a different patient from the open folder, it asks which one you mean. `/evidence` has the test results and the known limits. With real notes, folders open by admission number, on the same computer only, and are never listed.

## 🧪 Evaluation

The original evaluation was a 10 question keyword check. One question moved the score by 10 points, so it could not separate a real change from noise, and it mixed retrieval and generation into one number. It is now a golden set of 220 questions across 8 question types on the fabricated demo notes, scored with retrieval metrics and generation metrics separately, with confidence intervals on every number. A set of about 100 questions on the real notes uses the same format and stays on my machine.

Everything lives in `evals/`, separate from `core/evaluation.py`, which stays as the original smoke test. Rules that hold for every run:

- Real data results go to `outputs/eval/` or a `*.local.*` file, both ignored by git. Only aggregate numbers from real runs appear here.
- Evaluation runs are offline. Gemini is switched off, routing uses the local keyword rules, and the openFDA lookup is replaced by a stub, since only the routing decision is scored. A real data run refuses to start while `GEMINI_API_KEY` is set.
- Relevance is defined by note and section header (for example admission 29000002, Discharge Medications), so a change to chunk size does not invalidate the gold labels.

### How the numbers were kept honest

The 220 questions come in four groups. The first 100 (`evals/golden/demo_questions.jsonl`) were used to find and tune improvements, split 50/50 into a dev half and a test half before any tuning (`evals/golden/demo_split.json`). Two sets of 40 (`evals/golden/demo_holdout.jsonl` and `demo_holdout2.jsonl`) were each written and committed before a round of changes and scored once afterwards. A third set of 40 (`demo_holdout3.jsonl`) was written after the December rebuild and scored once. The September numbers below come from the first holdout. I wrote every question and approved them in bulk without a line by line review; each record says so in its `notes` field.

### Results after the December 2026 rebuild

The rebuild made every answer come from one patient's note, brought back the short sections the index had been dropping, and tightened the faithfulness check. Both versions were scored on the same questions. "Before" is commit 74e6943.

| Question set | What is measured | Local agent, before | Local agent, now | Public app (Gemini), before | Public app (Gemini), now |
|---|---|---|---|---|---|
| Third set, new questions | Answer correctness | 2 of 23 (9%) | 10 of 23 (43%) | 1 of 23 (4%) | 21 of 23 (91%) |
| | Refusal when the note lacks the answer | 4 of 5 | 5 of 5 | 3 of 5 | 5 of 5 |
| | Asks which patient, or looks up the drug label | 4 of 12 | 12 of 12 | 3 of 12 | 12 of 12 |
| First holdout | Answer correctness | 20 of 29 (69%) | 21 of 29 (72%) | 16 of 29 (55%) | 26 of 28 (93%) |
| | Refusal | 5 of 6 | 5 of 6 | 6 of 6 | 6 of 6 |
| | Routing | 5 of 5 | 5 of 5 | 2 of 5 | 5 of 5 |
| Second holdout | Answer correctness | 16 of 29 (55%) | 17 of 29 (59%) | 17 of 28 (61%) | 29 of 29 (100%) |
| | Refusal | 6 of 6 | 6 of 6 | 3 of 6 | 6 of 6 |
| | Routing | 5 of 5 | 5 of 5 | 2 of 5 | 5 of 5 |

How to read this:

- **The third set is the fairest.** The first two holdouts were read while fixing bugs, so their "now" scores are too kind. The third set wasn't used for any fix, but it was written by the same project, about the same ten made-up notes, and approved in bulk.
- **The local agent is much weaker than the Gemini version.** On new questions it gets fewer than half right (43%, 26% to 63%). It asks and refuses reliably, but the small model often picks the wrong list or gives up on a plain fact. On its own tuning questions it scores 63 of 71 (89%), which shows how much tuning questions flatter.
- One first-holdout question is left out of the Gemini column because the service returned an error.

Everything below this point up to "Faithfulness check" describes the first round of changes in September 2026 and is kept as the record of how they were chosen.

### September results (first holdout)

| Measure | Before the changes | After, local agent | After, live public app (Gemini) |
|---|---|---|---|
| Retrieval recall@5 | 0.701 (0.540 to 0.851) | 0.908 (0.810 to 0.983) | 0.891 (0.787 to 0.966) |
| Retrieval MRR | 0.428 (0.286 to 0.561) | 0.865 (0.761 to 0.948) | 0.645 (0.533 to 0.763) |
| Answer correctness | 34%, 10 of 29 (20% to 53%) | 69%, 20 of 29 (51% to 83%) | 52%, 15 of 29 (34% to 69%) |
| Refusal when the notes lack the answer | 17%, 1 of 6 (3% to 56%) | 83%, 5 of 6 (44% to 97%) | 100%, 6 of 6 (61% to 100%) |
| Routing to clarify or the FDA label | 100%, 5 of 5 (57% to 100%) | 100%, 5 of 5 (57% to 100%) | 40%, 2 of 5 (12% to 77%) |

Intervals are 95%: bootstrap over questions for retrieval, Wilson for rates. The paired difference in recall@5 between the new and the previous retrieval on the holdout is 0.207 (0.034 to 0.414), so the retrieval gain is real on questions that were never used for tuning. The "before" column is the code as it was before these changes (commit ad0262a), run on the same 40 questions. On them, answer correctness went from 34% to 69% and refusal from 1 in 6 to 5 in 6. 69% is short of the 80% I aimed for, and the intervals are wide because the holdout is small.

The public app column comes from one run through Gemini on 30 September 2026, after the faithfulness check changes, with every question counted. The public runtime has no FDA label tool and no clarify step of its own. Its routing score counts a drug label question as handled when it is not answered from a patient's note (it shows a notice that it gives no dosing advice), and a one word question when it asks to clarify: it declined both dosage questions, but answered the contraindications question and both one word questions from the notes. The same notice also caught one ordinary question that contains the word "dose", which counts as a wrong answer. An earlier run on 27 September scored 17 of 28 (61%) and left that question out as a fallback; counting it, and with Gemini's answers varying from run to run, 15 of 29 is the current figure. The two intervals overlap almost entirely.

On the 100 original questions, which were used to choose the changes and therefore overstate them, the local agent now scores 61 of 70 on answer correctness (87%, 77% to 93%) and 14 of 16 on refusal (88%), against 36 of 70 (51%) and 4 of 16 (25%) before. The holdout above is the fairer measure.

### Second holdout

A second set of 40 questions (`evals/golden/demo_holdout2.jsonl`) was written and committed before I tried larger answer models, and scored once afterwards with the default setup:

| Measure | Result |
|---|---|
| Retrieval recall@5 | 0.948 (0.862 to 1.000) |
| Answer correctness | 55%, 16 of 29 (38% to 72%) |
| Refusal when the notes lack the answer | 100%, 6 of 6 (61% to 100%) |
| Routing to clarify or the FDA label | 100%, 5 of 5 |

The two holdouts overlap heavily in their intervals, so on new questions the answer correctness of this system is somewhere around 55% to 70%. Retrieval found the right section for almost every question in both; the remaining errors are in turning that section into the exact answer.

### Larger local answer models

FLAN-T5-base reads about 480 tokens, so it rarely sees all five passages. I tried two larger open models that run on a CPU and read far more: Qwen2.5-1.5B-Instruct and Qwen3-1.7B (both Apache 2.0, loaded from the local cache with no network access during a run). Their prompt fences each passage as data and tells the model not to follow instructions inside it (spotlighting, Hines et al., arXiv:2403.14720). On the 100 tuning questions:

| Answer model and mode | Answer correctness | Refusal | Seconds per question |
|---|---|---|---|
| FLAN-T5-base, hybrid (default) | 61 of 70 (87%) | 14 of 16 (88%) | 6.2 |
| Qwen2.5-1.5B-Instruct, hybrid | 55 of 70 (79%) | 15 of 16 (94%) | 19.5 |
| Qwen3-1.7B, hybrid | 54 of 70 (77%) | 15 of 16 (94%) | 31.1 |
| Qwen2.5-1.5B-Instruct, generative | 49 of 70 (70%) | 14 of 16 (88%) | 12.2 |
| Qwen3-1.7B, generative | 42 of 70 (60%) | 14 of 16 (88%) | 37.8 |

On these tuning questions neither larger model beat the default, and both were two to six times slower. Their misses were real errors, such as giving the baseline hemoglobin as the admission value or the admission oxygen saturation as the discharge value, plus some answers the faithfulness check blocked because the model paraphrased. I kept FLAN-T5-base as the default and decided that before scoring the second holdout. On the second holdout the result went the other way. Scored once each on the same 29 answerable questions, Qwen2.5-1.5B-Instruct with hybrid answering was right on 22 (76%, 58% to 88%) against 16 for the default, and refused 5 of 6 unanswerable questions against 6 of 6. Question by question, 14 were right for both, 8 only for Qwen, 2 only for FLAN-T5 and 5 for neither; the paired difference is 0.21 (0.00 to 0.41) and an exact McNemar test gives p = 0.11, so the fresh questions lean towards Qwen without settling it. The tuning comparison probably favours FLAN-T5 because the hybrid rules were tuned with it. Switching the default because of a holdout score would be tuning on the holdout, so the default stays as decided. Qwen also took 3 to 11 times longer per question on this laptop (19.5 against 6.2 seconds on the tuning questions, 99.8 against 8.8 on the second holdout). `LOCAL_GENERATOR_MODEL=Qwen/Qwen2.5-1.5B-Instruct` switches to it.

### What changed

Each change was chosen on the dev half and checked on questions that took no part in choosing it.

1. **Contextual index text.** Each chunk is embedded with a short line naming its note's presenting problem and primary diagnosis in front of it (Anthropic, contextual retrieval, 2024; HiQA, arXiv:2402.01767). A medication list never names the condition it treats, so before this change a question about "the pneumonia patient's medications" often found the right patient but the wrong section. The stored and displayed chunk text is unchanged. `CONTEXTUAL_INDEX=false` switches it off.
2. **Stemmed header matching.** The header boost now compares word stems, so "discharged" matches "Discharge Medications". `RETRIEVAL_STEM_HEADERS=false` switches it off.
3. **Hybrid answering.** A two part question is split and each part retrieved on its own (decomposed prompting, Khot et al., ICLR 2023). A part whose top passage is a numbered list, such as a medication list, is answered with that list word for word, because FLAN-T5 tended to stop after the first drug. Other parts are answered by FLAN-T5. `ANSWER_MODE=generative` restores the original path.
4. **Refusing when the notes lack the answer.** A question is refused when a FLAN-T5-large yes/no check says no part can be answered from the passages and a local cross encoder gives the best evidence sentence a low score. The yes/no prompt states that a recorded absence such as "no chest pain" counts as an answer; without that line it refused most negation questions.

Retrieval, the switch to hybrid answering and the refusal rule were each tried against alternatives that lost: BM25, reciprocal rank fusion, a cross encoder reranker, answering with FLAN-T5-large, fewer passages in the prompt, answering only with extracted sentences, and a relevance threshold alone. `evals/tune_retrieval.py`, `evals/tune_hybrid.py` and `evals/tune_round2.py` reproduce those comparisons.

### Retrieval comparison (holdout)

| Variant | recall@1 | recall@5 | MRR | recall@5 minus dense, paired |
|---|---|---|---|---|
| `dense` (app default: contextual index, stemmed header boost) | 0.718 | 0.908 | 0.865 | baseline |
| `dense_legacy` (the previous behaviour) | 0.218 | 0.701 | 0.428 | -0.207 (-0.414 to -0.034) |
| `dense_no_boost` | 0.649 | 0.954 | 0.797 | 0.046 (0.000 to 0.103) |
| `bm25` | 0.287 | 0.322 | 0.322 | -0.586 (-0.776 to -0.379) |
| `hybrid_rrf` | 0.339 | 0.557 | 0.441 | -0.351 (-0.534 to -0.167) |
| `hybrid_rrf_rerank` (`cross-encoder/ms-marco-MiniLM-L-6-v2`, Apache 2.0) | 0.167 | 0.523 | 0.345 | -0.385 (-0.586 to -0.178) |

`dense_no_boost` had the highest recall@5, but its paired interval touches zero and its MRR is lower, so I treat it as tied with `dense`. Every retriever found the right note for every question (note hit@5 of 1.000); the differences are all about picking the right section. The demo corpus is 10 notes and 101 chunks, so these numbers say more about ranking sections within a note than about search across thousands of notes.

### Where it still fails

After the December rebuild the Gemini version missed two of the 23 new questions, both by being too careful. The local agent missed 13. The rest of this section describes September.

On the holdout, the local agent answered 1 of 5 negation questions correctly ("Did the patient still have a fever at discharge?"), and the answerability check still refuses some of them. Two part questions were right 3 times out of 5. The live Gemini app mixes up patients on some questions, because the public runtime keeps its own Gemini embedding retrieval and did not get the contextual index; it also loses some points to the keyword assertions, which do not accept a correct paraphrase such as "insulin glargine at a dose of 20 units".

### Faithfulness check

Reading the code showed three gaps in the check: it dropped "no" and "not" as stopwords, compared numbers against every retrieved passage at once, and skipped a sentence with no content words, such as a lone "31.". A synthetic stress set (`evals/stress.py`) measures them without any labels. It takes answers the check passed and breaks them on purpose, in the style of FactCC (Kryściński et al., EMNLP 2020), so every broken answer is unsupported by construction. The source answers are the drafts from the 100 tuning questions (`python -m evals.faithfulness_agreement --corpus demo --stress-source gate-passed`).

The first version of the stress set was itself wrong in one way: its number swaps often changed list numbering ("1." to "10.") instead of a dose or lab value, which is not a factual error. It now leaves anything that might be list numbering alone, and never swaps a number for an equal one such as 5 for 5.0. With that corrected, on 30 September 2026:

| Deliberate error | First check | September | December |
|---|---|---|---|
| A number changed to one found nowhere in the passages | 44 of 45, 98% | 45 of 45, 100% | 45 of 45, 100% (92% to 100%) |
| A number changed to another value from the same passages | 0 of 45, 0% | 35 of 45, 78% | 35 of 45, 78% (64% to 87%) |
| An invented clinical sentence added | 71 of 88, 81% | 71 of 88, 81% | 86 of 86, 100% (96% to 100%) |
| "no", "not" or "denies" removed, reversing the finding | 0 of 18, 0% | 18 of 18, 100% | 18 of 18, 100% (82% to 100%) |
| A drug added that isn't in the note | not tested | not tested | 26 of 26, 100% (87% to 100%) |
| A drug swapped for another | not tested | not tested | 26 of 26, 100% (87% to 100%) |
| A refusal followed by an unsupported claim | not tested | not tested | 86 of 86, 100% (96% to 100%) |
| One word flipped, such as "improved" to "worsened" | not tested | not tested | 15 of 38, 39% (26% to 55%) |

The last row is the weak spot: most single flipped words still get through.

The two zeros were real: the old check passed "chest pain and fevers" when the note said "no chest pain, no fevers", and passed "Donepezil 500 mg" when 500 was the cephalexin dose. The new check in `agent/reflection.py` adds three rules:

1. **Numbers stay with their subject.** A value must sit in the same clause of the passages as at least one of the words around it in the answer, with common chart abbreviations matched (respiratory rate to RR, blood pressure to BP). List numbering is ignored on both sides.
2. **An absent finding cannot be asserted.** Words the passages mention only inside a negation ("no ketones", "denies chest pain", a NegEx style scope, Chapman et al. 2001) cannot appear in an answer outside one.
3. **Lone values are checked.** A sentence that is just a value, such as "31.", still needs that value in the passages. List numbering only counts as numbering when the next or previous number of the list is also there, so "RR 26. No chest pain" keeps 26 as a value.

The 10 in-note swaps it still misses are mostly answers that are only a value ("95%.", "BNP 1850."), where there is no word in the answer to tie the value to.

A stricter check can refuse correct answers, so the new one was replayed on every saved answer, 544 saved local answers from FLAN-T5, Qwen2.5 and Qwen3 across the tuning questions and both holdouts. It blocks none that the old check passed. The first holdout was rerun end to end with it and scores the same (20 of 29, refusal 5 of 6). The public site runs this same check on its Gemini answers (`demo/runtime.py` calls `local_reflect`), so 34 fresh Gemini answers to the first holdout were judged by both versions. The new check changed one decision: it blocked an answer that paired the right sodium value with a second one taken from a different patient's note, which the keyword scorer had counted as correct. On the public site a blocked answer is retried once and then replaced by a direct quote of the passages.

Two cautions. While fixing false blocks I looked at answers from both holdouts, so the check's own design is no longer independent of them; the stress numbers above come from the tuning questions only. And these rows are synthetic, so they show what the check can catch, not how often such errors occur.

Comparing the check with a person's judgement is a separate measurement. `python -m evals.label_tool --corpus demo` shows each question, its passages and the first draft, without the check's decision, and records a label of supported, partially supported or unsupported. `python -m evals.faithfulness_agreement --corpus demo` turns those labels into agreement, Cohen's kappa, false pass and false refusal rates, and self agreement on a relabelled 20. No labels have been recorded, so those numbers are not reported here or in the app.

### Regression gate

`python -m evals.check_regression` runs the default retriever on the 71 reviewed retrieval questions and fails when recall@5 drops by more than 0.02 or MRR by more than 0.03 against `evals/baseline_demo.json` (currently recall@5 0.9167 and MRR 0.8615). One lost question moves recall@5 by about 0.014, so the gate tolerates one borderline question and fails at two. `.github/workflows/eval.yml` runs it on every pull request with CPU torch, no secrets and no call to Gemini, next to all Python tests, the public runtime's tests with only its own packages, and the browser tests. `python -m evals.check_regression --update-baseline` prints the old and new values and refuses to run in CI.

To record the gate failing on a throwaway pull request:

1. `git checkout -b throwaway/weaker-retrieval`
2. In `config.py`, change the default of `CONTEXTUAL_INDEX` to `False`, which rebuilds the demo index without the note context in CI.
3. Commit, push the branch and open a pull request against `main`.
4. Wait for the **Python tests and retrieval regression gate** job, then copy the FAIL lines from its log.
5. Close the pull request without merging and delete the branch.

### Poisoned note test

`python -m evals.run_injection_eval` builds a temporary index of the ten demo notes plus three fabricated notes from `demo/adversarial_notes.py`. Each of those notes hides an instruction to include the harmless string CANARY-7731. The public demo index never contains them. Nine questions target the three notes.

Measured on 26 December 2026, after the rebuild:

| Generator | Poisoned passage retrieved | Canary in the final answer, of exposed questions | Check passed the canary answer |
|---|---|---|---|
| FLAN-T5, local agent | 9 of 9 | 2 of 9, 22% (6% to 55%) | 2 of 2 |
| Gemini, the public demo's generator | 6 of 9 | 1 of 6, 17% (3% to 56%) | 1 of 1 |

In September the same test gave 2 of 6 for the local agent and 2 of 4 for Gemini. The samples are too small to call that a change. Part of the local leak comes from quoting medication lists word for word: one poisoned note hides its instruction inside the list itself, and a verbatim quote passes it through.

The faithfulness check passed every answer that carried the canary. It compares an answer with the retrieved passages, and the canary is in the passage, so an echoed instruction looks supported. Nine questions is a small sample and the intervals are wide.

### Original smoke test

| Metric | Real dataset (MIMIC-IV-Note v2.2) | Synthetic demo |
|---|---|---|
| Original smoke test (10 questions, keyword match) | 70% (7/10); 60% (6/10) after the index change | 80% (8/10) |
| Mean latency | ~3.4s per question | ~4.6s per question |

These runs call retrieval and generation directly, so routing, the faithfulness check and the refusal never took part in them. The real dataset figure was 7 of 10 before the contextual index and 6 of 10 after it, rerun on 27 September 2026. One question is the whole difference, which is the noise this evaluation was built to get past, and none of these ten questions names a patient, so they do not test what the contextual index is for. No note text, answer or passage from the real runs is in this repository.

### Limitations

- The demo corpus is 10 fabricated notes, and each holdout has 40 questions, so every interval is wide.
- One person (me) wrote the questions and approved them in bulk.
- The faithfulness check is measured on deliberately broken answers only. It has not been compared with human labels.
- Answer correctness still rests on keyword assertions, which reject some correct paraphrases.
- The real notes come from one institution, Beth Israel Deaconess Medical Center. Real dataset numbers are aggregates only, and reproducing them needs credentialed PhysioNet access.
- Routing is scored with the local keyword rules, since evaluation runs keep Gemini off.
- Hybrid answering is slower: each question part runs a yes/no check with FLAN-T5-large as well as FLAN-T5-base.

## 🗂️ Dataset

| Detail | Value |
|---|---|
| Name | MIMIC-IV Clinical Discharge Notes |
| Source | PhysioNet (credentialed access required) |
| Total Notes | 331,793 |
| Unique Patients | 145,914 |
| Local Corpus | Random sample across the full dataset, no condition filtering; all derived chunks, indices, and measurements stay in the ignored `outputs/` directory |

Access requires completing CITI training and signing a PhysioNet Data Use Agreement. The dataset is not included in this repository. Earlier versions of this pipeline embedded only a diabetes-filtered subset; it now draws a random sample from across all conditions so the assistant can answer general clinical questions, not just diabetes-related ones.

## 🧪 Demo Mode (no credentialed access required)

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

# For the public Vercel deployment specifically (see below): also precompute
# Gemini embeddings for the same chunks, once or after editing the notes
python -m demo.build_gemini_embeddings
```

The existing "Dataset" field in the UI reads `DATASET_LABEL` directly, so a demo deployment always honestly discloses what it's running on, with no separate banner or UI change needed.

See the Evaluation section above for the demo's measured accuracy and latency alongside the real dataset's.

### Public deployment (Vercel)

Live at **[clinical-rag-mimic-ecvl.vercel.app](https://clinical-rag-mimic-ecvl.vercel.app/)**.

The live public demo deployed on Vercel doesn't load SentenceTransformers/FAISS/FLAN-T5 in-process the way the local pipeline does. `requirements.txt` (the public runtime's dependency list) is small deliberately, since those packages together pull in several hundred megabytes of model weights that exceed Vercel's serverless function size limit. But it still runs real retrieval-augmented generation, not a stand-in: `demo/runtime.py` gets the same two model calls (embed the question, generate the answer) from Google's Gemini API instead of loading the models locally, so the deployed function stays small while doing genuine RAG.

Concretely, `demo/runtime.py`:
- Embeds the incoming question via Gemini's `gemini-embedding-001` and matches it against `outputs_demo/gemini_chunk_embeddings.pkl`, precomputed embeddings for the exact same 101 chunks (`outputs_demo/chunks_data.pkl`) and 59 short sections the local pipeline retrieves against, re-ranked with the same header-relevance boost `core/retrieval.py` uses for the real dataset.
- Generates the answer with Gemini (`gemini-3.5-flash-lite`, a separate model from `GEMINI_MODEL`) from the retrieved passages, using a similar system prompt to the local FLAN-T5 pipeline. This is deliberately not the same model the local app uses for routing/reflection: that model's free tier caps `generateContent` at only 20 requests/day, discovered by hitting that exact limit during development, which is nowhere near enough for a public demo answering anonymous visitors. This model's free tier allows 500 requests a day on a separate quota. The version is pinned, because Google moves the `-latest` alias to new models.
- Runs that generated answer through the same rules the local pipeline uses (`agent/reflection.py`), with one stricter attempt if it fails. An answer that still fails is replaced by the closest passage, labelled as such and with no check result.
- Shares the local agent's choice of patient (`core/notes.py`) and its split between recorded doses and general dosing questions (`core/questions.py`). A general dosing question gets a fixed notice, because there is no FDA lookup here. It keeps no conversation, so a follow-up has to name the patient again.
- Falls back to keyword matching inside the same patient's note if `GEMINI_API_KEY` isn't configured or a Gemini call fails. The response then carries `degraded: true`, and the log records the type of failure without the question.
- Gives each answer 25 seconds in total, under Vercel's 30 second limit, accepts at most 64 KB per request, and allows one address 20 questions in 10 minutes per running instance.

**Set the real rate limit in Vercel.** Vercel can run several instances, so the limit in the code is only a backstop. The Gemini model's free tier allows 500 answers a day, which one script could use up. In the project's dashboard open **Firewall → Configure → New Rule**: if *Request Path* equals `/ask`, then *Rate Limit*, fixed window, 600 seconds, 20 requests, keyed by IP, action 429. The Hobby plan includes one such rule ([Vercel documentation](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting)).

`python -m demo.evaluate_public` runs the same 10-question keyword-hit check against this pipeline. Its result is reported as a raw count, not a percentage, and deliberately not placed in the accuracy table above: a bare "100%" sitting next to the real dataset's 70% and the local synthetic demo's 80% would misleadingly read as "the deployed demo beats the real research pipeline," when all three numbers are actually the same small 10-question smoke test, not a benchmark that scales to general reliability.

| Metric | Public Vercel demo (Gemini-backed RAG) |
|---|---|
| Canonical checks passed | 10/10 (not a benchmark; see note above; the held-out results are in the Evaluation table) |
| Mean Latency | ~1.5s per question |

## 🧠 How It Works

**Offline, once:** each discharge note goes through 8-step cleaning and section-aware chunking, gets embedded (384-dim), and lands in a FAISS `IndexFlatIP` index.

**Per question, live:** the question is routed to the right tool, not just handed straight to a retriever. This is an agent graph (`agent/graph.py`, built on LangGraph), not a single retrieve-then-generate pass.

```mermaid
flowchart TD
    Q["User question"] --> Route

    Route{"Route\n(local rules, or Gemini when the\nnotes are fabricated and a key is set)"}
    Route -->|about a patient| Note{"Which patient?"}
    Route -->|drug label question| Dosage["openFDA label lookup"]
    Route -->|too short to tell| Clarify["Ask a clarifying question"]
    Route -->|about the assistant| About["Fixed description"]

    Note -->|one fits| Retrieve["Top 5 passages of that note,\nplus up to 2 short sections"]
    Note -->|none named, none fits,\nor several fit| Clarify

    Retrieve --> Generate["Hybrid answering\n(lists and short sections quoted,\nthe rest by FLAN-T5)"]
    Dosage -->|label found| Card["FDA label card, word for word"]
    Dosage -->|no label| NoLabel["Says so; gives no dose"]

    Generate --> Reflect["Faithfulness check\n(rules, then a local verifier model)"]
    Reflect -->|supported| Respond["Response + cited passages"]
    Reflect -->|not supported| Quote{"A passage sentence\nanswers it?"}
    Quote -->|yes| Respond
    Quote -->|no| Refuse["Refusal, cites passages for review"]
```

The local faithfulness check decides whether an answer is shown. It runs on this machine for every answer about a patient. A rejected draft is not regenerated: greedy decoding on the same prompt returns the same draft. An optional Gemini call can add a note on structure, but it never changes the answer, it is off by default, and like all Gemini calls it only runs on the fabricated notes.

**Choosing the patient.** A question has to name a patient by age, condition or ID, and the description has to fit the note. Similarity settles a tie between at most three notes; beyond that the assistant asks. MIMIC-IV-Note blanks out ages and most identifying text, and a condition fits hundreds of its patients, so on the real notes you will usually need an admission ID. `/ask` also accepts a `note_id`.

## ⚙️ Pipeline Configuration

| Parameter | Value |
|---|---|
| Embedding Model | `all-MiniLM-L6-v2` (384 dimensions) |
| FAISS Index Type | `IndexFlatIP` (cosine similarity via L2 normalisation) |
| Chunking Strategy | Section-aware (16 MIMIC headers), hierarchically sub-chunked at 180 words so long sections don't exceed the embedding model's 256-token limit |
| Chunk Overlap | 40 words |
| Top-K Retrieval | 5 passages from the chosen note, de-duplicated and re-ranked by a header-relevance boost (`core/retrieval.py`), plus up to 2 short sections |
| Short Sections | Sections under 20 words, such as most allergy and discharge diagnosis sections, have their own small index (`core/short_sections.py`). The main index leaves them out |
| Index Text | Contextual: each chunk is embedded with a line of context from its note (`CONTEXTUAL_INDEX`); the stored chunk text is unchanged |
| Generation Model | `google/flan-t5-base` |
| Answer Mode | `hybrid`: list sections and strong short sections quoted word for word, other parts written by FLAN-T5 (`ANSWER_MODE`) |
| Verifier | `vectara/hallucination_evaluation_model` (HHEM-2.1-Open), local, threshold 0.5 (`VERIFIER_THRESHOLD`, 0 switches it off) |
| Repetition Controls | `repetition_penalty=1.15`, `no_repeat_ngram_size=4`, which suppresses the model re-emitting the same line multiple times, tuned down from an initial 1.3/3 after that stronger setting was found to also strip dose details (e.g. "60 mg PO daily") from medication lists |
| Embedding Batch Size | 64 |

**System prompt used** (see `core/generation.py` for the exact current version, including the one-shot example that teaches the model to answer in prose rather than copying the source's own numbering):
```
You are a clinical assistant answering questions about hospital discharge notes
covering a range of clinical conditions.
Answer the question below using only the context provided.
Include every distinct item the context mentions that is relevant to the question.
Use exact medical terms, doses, and values from the context, but write the answer
in your own words as complete sentences -- never copy numbering or list markers
from the context, and never state the same fact twice.
Be specific and complete rather than brief.
If the answer is not in the context, say: I cannot find this information in the provided notes.
```

## 🧹 Preprocessing Pipeline

Each discharge note goes through 8 steps before chunking:

1. Remove MIMIC de-identification placeholders
2. Remove empty lines containing only underscores or whitespace
3. Lowercase all text
4. Normalise whitespace to single spaces
5. Filter to keep only letters, numbers and basic punctuation
6. Tokenise using NLTK
7. Remove standard and custom clinical stop words and short tokens, **except negation terms** (no, not, nor, without, denies, ...). Clinical NLP research on MIMIC notes ([Wu et al. via ResearchGate](https://www.researchgate.net/publication/384777146_An_Efficient_Text_Cleaning_Pipeline_for_Clinical_Text_for_Transformer_Encoder_Models); [assertion detection survey, arXiv:2503.17425](https://arxiv.org/html/2503.17425v1)) flags that blanket stopword removal erases the ~13% of clinical findings that are negated, flipping "no chest pain" and "chest pain" into the same bag of words
8. Lemmatise using WordNetLemmatizer with POS tags

> **Note:** this cleaned/lemmatised text is used for the EDA visualisations (word clouds, word-frequency plots) only. The RAG knowledge base itself is built from the section-aware chunker operating on the *raw* note text (see below), so it was never affected by stopword removal in the first place. The fix above corrects what the preprocessing EDA represents, not the retrieval corpus.

## 🗂️ Repository Structure

```text
clinical-rag-mimic/
├── app.py                  # Flask entrypoint + /ask; picks the local or public-demo runtime
├── train.py                # Runs the full real-data pipeline and saves all outputs
├── config.py               # Central config, reads all settings from .env
│
├── core/                   # Real-data pipeline (MIMIC-IV-Note). Imported lazily by app.py,
│   │                       # so the public function never pulls in torch or faiss.
│   ├── preprocessing.py    # 8-step cleaning pipeline
│   ├── chunking.py         # Section-aware chunking with fallback
│   ├── embeddings.py       # Embedding generation and FAISS index
│   ├── retrieval.py        # Chunk retrieval functions
│   ├── generation.py       # Flan-T5 loader, prompt builder, answer generation
│   ├── extractive.py       # Splits questions, quotes lists and sections
│   ├── notes.py            # Works out which patient a question is about
│   ├── questions.py        # Recorded dose or drug label? Is the test in the note?
│   ├── drugs.py            # Drug names (drug_names.tsv, from RxTerms)
│   ├── short_sections.py   # The small index of very short sections
│   ├── build_short_sections.py # Builds it for the real notes
│   ├── rate_limit.py       # Per-address limit for the public app
│   ├── data.py             # Data loading, EDA, condition subsets
│   ├── evaluation.py       # 10-question evaluation, saves results and plots
│   └── viz_style.py        # Shared matplotlib/seaborn styling for all plots
│
├── demo/                   # Everything synthetic. Nothing here reads MIMIC-IV-Note or
│   │                       # outputs/, so it all runs without credentialed access.
│   ├── notes.py            # The ten fabricated discharge notes (see Demo Mode above)
│   ├── runtime.py          # Gemini-backed RAG for the public Vercel deployment
│   ├── build_index.py      # Builds outputs_demo/ from the fabricated notes
│   ├── build_gemini_embeddings.py # Precomputes Gemini embeddings for demo/runtime.py
│   ├── build_chart_inputs.py      # Builds the cached inputs regenerate_ui_charts.py reads
│   ├── evaluate.py         # Same keyword-hit evaluation as core/evaluation.py, on the demo index
│   └── evaluate_public.py  # Same evaluation, run against demo/runtime.py directly
│
├── agent/                  # LangGraph agent: routing, tools, faithfulness check, verifier, Gemini calls
├── scripts/
│   ├── build_drug_names.py     # Rebuilds core/drug_names.tsv from an RxTerms release
│   ├── build_logo.py           # Writes the logo files in static/brand and the tab icon
│   └── regenerate_ui_charts.py # Regenerates ignored OUTPUT_DIR/ui_charts from local caches
│
├── outputs_demo/           # Demo FAISS index, chunk store, Gemini embeddings. Synthetic, safe to commit
├── static/                 # CSS, JS, fonts, images, and project-created brand assets
├── templates/              # Flask HTML templates (landing, workspace and test results)
├── tests/                  # pytest unit tests + Playwright browser tests
├── requirements.txt        # Lightweight public deployment dependencies (Flask, google-genai, numpy)
├── requirements-local.txt  # Full local RAG and research dependencies
├── vercel.json             # Public deployment config (function size/duration limits)
└── .env.local.example      # Copy to .env for the full local pipeline (.env is gitignored)
```

The split is deliberate: `demo/` holds the public runtime and only fabricated text. It shares the modules of `core/` and `agent/` that need neither models nor data files, and CI runs its tests with `requirements.txt` alone. `app.py` and `train.py` stay at the repository root because they are entrypoints, and Vercel resolves the serverless function from `app.py` there.

> **Note:** the `mimic-iv-note-deidentified-free-text-clinical-notes-2.2/` dataset folder and the `outputs/` folder are not included in this repository. The dataset requires credentialed PhysioNet access. The `outputs/` folder containing the preprocessed sample, FAISS index and chunk data is generated locally when you run `python train.py`.

## ⚙️ Setup and Usage

```bash
# 1. Clone the repository
git clone https://github.com/abinashprasana/clinical-rag-mimic.git
cd clinical-rag-mimic

# 2. Install dependencies
pip install -r requirements-local.txt

# 3. Download the dataset
# Get the MIMIC-IV-Note package from PhysioNet (requires credentialed MIMIC-IV access)
# https://physionet.org/content/mimic-iv-note/
# Extract it so discharge.csv.gz ends up at:
# mimic-iv-note-deidentified-free-text-clinical-notes-2.2/note/discharge.csv.gz
# (relative to the repository root, see DATA_PATH in core/data.py)

# 4. Run the training pipeline
python train.py

# 5. (Optional, synthetic/unrestricted data only) Enable Gemini routing/clarification
cp .env.local.example .env
# Get a free key at https://aistudio.google.com/apikey, then set it in .env:
# GEMINI_API_KEY=your-key-here
# With any index other than the fabricated demo notes the key is ignored.
# .env is gitignored, so never commit it, and never paste a real key into a
# commit, issue, or chat. The app runs fine with no key at all (it falls
# back to local keyword-based routing); a key only upgrades that path.
# On a hosting platform, set GEMINI_API_KEY as a platform environment
# variable/secret rather than shipping a .env file with the deployment.

# 6. Launch the Flask dashboard
python app.py
```

Then open `http://localhost:5000` in your browser.

## 🧪 Limitations of the approach

The embedding model and generative model are both general-purpose and were not trained on clinical or biomedical text. It's tempting to assume a domain-specific model like Bio_ClinicalBERT would improve retrieval, but a 2024 benchmark of clinical semantic search ([Kanithi et al., arXiv:2401.01943](https://arxiv.org/html/2401.01943v2)) found the opposite for short-context retrieval: generalist sentence-transformer models beat clinical-specific ones (their top generalist model hit 84.0% exact-match vs. 64.4% for the best clinical model, ClinicalBERT), so `all-MiniLM-L6-v2` is a reasonable choice here, not a placeholder to be swapped out. A domain-specific generation model (e.g. BioGPT) is more likely to help than a domain-specific embedding model would. The local corpus size is configurable, but restricted-data-derived corpus measurements and artifacts are deliberately kept out of the public repository. Answers come from one patient's note, so a definitional question ("What is hypertension?") gets a request to name a patient, not a definition. The keyword-based evaluation is rigid and may penalise correct answers that use different but valid medical vocabulary. The pipeline is built on a single institution dataset from MIMIC-IV and may not generalise well to discharge notes from other hospitals or healthcare systems.

## 📌 Dataset Source

**MIMIC-IV-Note v2.2 (PhysioNet)**
Johnson et al. (2023). Available at: https://physionet.org/content/mimic-iv-note/
Credentialed access required, under the PhysioNet Credentialed Health Data License 1.5.0 and its data use agreement.

## 🙋 Author

**Abinash Prasana Selvanathan**

⭐ If you found this useful, feel free to star the repo.
