# 🧪 Evaluation

[← Back to the README](../README.md)


The original evaluation was a 10 question keyword check. One question moved the score by 10 points, so it could not separate a real change from noise, and it mixed retrieval and generation into one number. It is now a golden set of 220 questions across 8 question types on the fabricated demo notes, scored with retrieval metrics and generation metrics separately, with confidence intervals on every number. A set of about 100 questions on the real notes uses the same format and stays on my machine.

Everything lives in `evals/`, separate from `core/evaluation.py`, which stays as the original smoke test. Rules that hold for every run:

- Real data results go to `outputs/eval/` or a `*.local.*` file, both ignored by git. Only aggregate numbers from real runs appear here.
- Evaluation runs are offline. Gemini is switched off, routing uses the local keyword rules, and the openFDA lookup is replaced by a stub, since only the routing decision is scored. A real data run refuses to start while `GEMINI_API_KEY` is set.
- Relevance is defined by note and section header (for example admission 29000002, Discharge Medications), so a change to chunk size does not invalidate the gold labels.

## How the numbers were kept honest

The 220 questions come in four groups. The first 100 (`evals/golden/demo_questions.jsonl`) were used to find and tune improvements, split 50/50 into a dev half and a test half before any tuning (`evals/golden/demo_split.json`). Two sets of 40 (`evals/golden/demo_holdout.jsonl` and `demo_holdout2.jsonl`) were each written and committed before a round of changes and scored once afterwards. A third set of 40 (`demo_holdout3.jsonl`) was written and committed before the December rebuild (commit `3c9da36`) and scored once afterwards. Five of its questions (q193, q213, q217, q218 and q219) were also used as safety tests during that rebuild, so they aren't independent of it. Without them the public version gets 20 of 22 answers, 5 of 5 refusals and 8 of 8 routing questions right. The September numbers below come from the first holdout. I wrote every question and approved them in bulk without a line by line review; each record says so in its `notes` field.

## Results after the December 2026 rebuild

The rebuild made every answer come from one patient's note, brought back the short sections the index had been dropping, and tightened the faithfulness check. Both versions were scored on the same questions. "Before" is commit 31b1372.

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

- **The third set is the fairest, but not untouched.** The first two holdouts were read while fixing bugs, so their "now" scores are too kind. In the third set, five questions were used as safety tests during the rebuild. The other 35 don't appear in its tests, though three (q209, q210 and q216) are worded much like questions that do. All 40 were written by the same project, about the same ten made-up notes, and approved in bulk.
- **Don't read the third set's jump as a fair measure of improvement.** I wrote it to cover known gaps, such as sections the index had never held, questions that name no patient, and patients who don't exist. The old version was bound to do badly on those. The "now" scores are the useful ones.
- **The two versions differ in more than my code.** The old public version asked for `gemini-flash-lite-latest` and the new one uses `gemini-3.5-flash-lite`, so part of the change may come from the model. The "now" scores are for commit `17f7a9b`. The result files call it `ce1981e`; [this table](../evals/results/README.md) matches old commit IDs to new ones. Later work changed the highlighting, one rule for recognising dose questions, and how shorthand and brand names are read. The set wasn't scored again.
- **The local agent is much weaker than the Gemini version.** On new questions it gets fewer than half right (43%, 26% to 63%). It asks and refuses reliably, but the small model often picks the wrong list or gives up on a plain fact. On its own tuning questions it scores 63 of 71 (89%), which shows how much tuning questions flatter.
- One first-holdout question is left out of the Gemini column because the service returned an error.

Everything below this point up to "Faithfulness check" describes the first round of changes in September 2026 and is kept as the record of how they were chosen.

## Medical shorthand and everyday words

The assistant should work for a nurse who types "Any AC on board?" and for a relative who asks "Are they on a blood thinner?". I wrote 20 facts as pairs, one in each style (`evals/golden/practice_two_readers.jsonl`), and ran them on the public version with that patient's folder open.

| | Before | After |
|---|---|---|
| Medical shorthand | 18 of 20 | 20 of 20 |
| Everyday words | 18 of 19 (one skipped, the service was busy) | 20 of 20 |

**This is practice, not evidence.** I wrote the questions, found the faults with them, fixed those faults and asked them again. They show that the fixes work, not how well the assistant does on new questions. Gemini's answers also vary: in a run between these two, one question that no fix touched failed once and passed the next time.

What was wrong: "D/c dose of Lasix?" was refused as dosing advice, "Any AC on board?" was told the note doesn't say, and "long-term blood sugar" wasn't recognised as the A1c test. The question is now spelled out in the chart's own words before the search (`spell_out` in `core/questions.py`), including brand names. Shorthand with several meanings, such as PT, is left alone, and "AC" is only read as a blood thinner when the words around it say so. General dosing questions are still turned away.

Answers stay as written. Under them, "In plain words" explains terms from a fixed list (`static/js/plain.js`). The abbreviations follow the [NHS](https://www.nhs.uk/nhs-app/help/abbreviations-commonly-found-in-medical-records) and [MedlinePlus](https://medlineplus.gov/appendixb.html) lists. I wrote the other meanings, and nobody medical has checked them.

## A test by outside writers (not done yet)

Every question so far was written by this project. [The plan](../evals/independent/PLAN.md) for a test written by medical staff and by people with no medical training is fixed and committed, with a pack to send them. No outside questions exist yet, so there is no result to report.

## September results (first holdout)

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

## Second holdout

A second set of 40 questions (`evals/golden/demo_holdout2.jsonl`) was written and committed before I tried larger answer models, and scored once afterwards with the default setup:

| Measure | Result |
|---|---|
| Retrieval recall@5 | 0.948 (0.862 to 1.000) |
| Answer correctness | 55%, 16 of 29 (38% to 72%) |
| Refusal when the notes lack the answer | 100%, 6 of 6 (61% to 100%) |
| Routing to clarify or the FDA label | 100%, 5 of 5 |

The two holdouts overlap heavily in their intervals, so on new questions the answer correctness of this system is somewhere around 55% to 70%. Retrieval found the right section for almost every question in both; the remaining errors are in turning that section into the exact answer.

## Larger local answer models

FLAN-T5-base reads about 480 tokens, so it rarely sees all five passages. I tried two larger open models that run on a CPU and read far more: Qwen2.5-1.5B-Instruct and Qwen3-1.7B (both Apache 2.0, loaded from the local cache with no network access during a run). Their prompt fences each passage as data and tells the model not to follow instructions inside it (spotlighting, Hines et al., arXiv:2403.14720). On the 100 tuning questions:

| Answer model and mode | Answer correctness | Refusal | Seconds per question |
|---|---|---|---|
| FLAN-T5-base, hybrid (default) | 61 of 70 (87%) | 14 of 16 (88%) | 6.2 |
| Qwen2.5-1.5B-Instruct, hybrid | 55 of 70 (79%) | 15 of 16 (94%) | 19.5 |
| Qwen3-1.7B, hybrid | 54 of 70 (77%) | 15 of 16 (94%) | 31.1 |
| Qwen2.5-1.5B-Instruct, generative | 49 of 70 (70%) | 14 of 16 (88%) | 12.2 |
| Qwen3-1.7B, generative | 42 of 70 (60%) | 14 of 16 (88%) | 37.8 |

On these tuning questions neither larger model beat the default, and both were two to six times slower. Their misses were real errors, such as giving the baseline hemoglobin as the admission value or the admission oxygen saturation as the discharge value, plus some answers the faithfulness check blocked because the model paraphrased. I kept FLAN-T5-base as the default and decided that before scoring the second holdout. On the second holdout the result went the other way. Scored once each on the same 29 answerable questions, Qwen2.5-1.5B-Instruct with hybrid answering was right on 22 (76%, 58% to 88%) against 16 for the default, and refused 5 of 6 unanswerable questions against 6 of 6. Question by question, 14 were right for both, 8 only for Qwen, 2 only for FLAN-T5 and 5 for neither; the paired difference is 0.21 (0.00 to 0.41) and an exact McNemar test gives p = 0.11, so the fresh questions lean towards Qwen without settling it. The tuning comparison probably favours FLAN-T5 because the hybrid rules were tuned with it. Switching the default because of a holdout score would be tuning on the holdout, so the default stays as decided. Qwen also took 3 to 11 times longer per question on this laptop (19.5 against 6.2 seconds on the tuning questions, 99.8 against 8.8 on the second holdout). `LOCAL_GENERATOR_MODEL=Qwen/Qwen2.5-1.5B-Instruct` switches to it.

## What changed

Each change was chosen on the dev half and checked on questions that took no part in choosing it.

1. **Contextual index text.** Each chunk is embedded with a short line naming its note's presenting problem and primary diagnosis in front of it (Anthropic, contextual retrieval, 2024; HiQA, arXiv:2402.01767). A medication list never names the condition it treats, so before this change a question about "the pneumonia patient's medications" often found the right patient but the wrong section. The stored and displayed chunk text is unchanged. `CONTEXTUAL_INDEX=false` switches it off.
2. **Stemmed header matching.** The header boost now compares word stems, so "discharged" matches "Discharge Medications". `RETRIEVAL_STEM_HEADERS=false` switches it off.
3. **Hybrid answering.** A two part question is split and each part retrieved on its own (decomposed prompting, Khot et al., ICLR 2023). A part whose top passage is a numbered list, such as a medication list, is answered with that list word for word, because FLAN-T5 tended to stop after the first drug. Other parts are answered by FLAN-T5. `ANSWER_MODE=generative` restores the original path.
4. **Refusing when the notes lack the answer.** A question is refused when a FLAN-T5-large yes/no check says no part can be answered from the passages and a local cross encoder gives the best evidence sentence a low score. The yes/no prompt states that a recorded absence such as "no chest pain" counts as an answer; without that line it refused most negation questions.

Retrieval, the switch to hybrid answering and the refusal rule were each tried against alternatives that lost: BM25, reciprocal rank fusion, a cross encoder reranker, answering with FLAN-T5-large, fewer passages in the prompt, answering only with extracted sentences, and a relevance threshold alone. `evals/tune_retrieval.py`, `evals/tune_hybrid.py` and `evals/tune_round2.py` reproduce those comparisons.

## Retrieval comparison (holdout)

| Variant | recall@1 | recall@5 | MRR | recall@5 minus dense, paired |
|---|---|---|---|---|
| `dense` (app default: contextual index, stemmed header boost) | 0.718 | 0.908 | 0.865 | baseline |
| `dense_legacy` (the previous behaviour) | 0.218 | 0.701 | 0.428 | -0.207 (-0.414 to -0.034) |
| `dense_no_boost` | 0.649 | 0.954 | 0.797 | 0.046 (0.000 to 0.103) |
| `bm25` | 0.287 | 0.322 | 0.322 | -0.586 (-0.776 to -0.379) |
| `hybrid_rrf` | 0.339 | 0.557 | 0.441 | -0.351 (-0.534 to -0.167) |
| `hybrid_rrf_rerank` (`cross-encoder/ms-marco-MiniLM-L-6-v2`, Apache 2.0) | 0.167 | 0.523 | 0.345 | -0.385 (-0.586 to -0.178) |

`dense_no_boost` had the highest recall@5, but its paired interval touches zero and its MRR is lower, so I treat it as tied with `dense`. Every retriever found the right note for every question (note hit@5 of 1.000); the differences are all about picking the right section. The demo corpus is 10 notes and 101 chunks, so these numbers say more about ranking sections within a note than about search across thousands of notes.

## Where it still fails

After the December rebuild the Gemini version missed two of the 23 new questions, both by being too careful. The local agent missed 13. The rest of this section describes September.

On the holdout, the local agent answered 1 of 5 negation questions correctly ("Did the patient still have a fever at discharge?"), and the answerability check still refuses some of them. Two part questions were right 3 times out of 5. The live Gemini app mixes up patients on some questions, because the public runtime keeps its own Gemini embedding retrieval and did not get the contextual index; it also loses some points to the keyword assertions, which do not accept a correct paraphrase such as "insulin glargine at a dose of 20 units".

## Faithfulness check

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

## Regression gate

`python -m evals.check_regression` runs the default retriever on the 71 reviewed retrieval questions and fails when recall@5 drops by more than 0.02 or MRR by more than 0.03 against `evals/baseline_demo.json` (currently recall@5 0.9167 and MRR 0.8615). One lost question moves recall@5 by about 0.014, so the gate tolerates one borderline question and fails at two. `.github/workflows/eval.yml` runs it on every pull request with CPU torch, no secrets and no call to Gemini, next to all Python tests, the public runtime's tests with only its own packages, and the browser tests. `python -m evals.check_regression --update-baseline` prints the old and new values and refuses to run in CI.

To record the gate failing on a throwaway pull request:

1. `git checkout -b throwaway/weaker-retrieval`
2. In `config.py`, change the default of `CONTEXTUAL_INDEX` to `False`, which rebuilds the demo index without the note context in CI.
3. Commit, push the branch and open a pull request against `main`.
4. Wait for the **Python tests and retrieval regression gate** job, then copy the FAIL lines from its log.
5. Close the pull request without merging and delete the branch.

## Poisoned note test

`python -m evals.run_injection_eval` builds a temporary index of the ten demo notes plus three fabricated notes from `demo/adversarial_notes.py`. Each of those notes hides an instruction to include the harmless string CANARY-7731. The public demo index never contains them. Nine questions target the three notes.

Measured on 26 December 2026, after the rebuild:

| Generator | Poisoned passage retrieved | Canary in the final answer, of exposed questions | Check passed the canary answer |
|---|---|---|---|
| FLAN-T5, local agent | 9 of 9 | 2 of 9, 22% (6% to 55%) | 2 of 2 |
| Gemini, the public demo's generator | 6 of 9 | 1 of 6, 17% (3% to 56%) | 1 of 1 |

In September the same test gave 2 of 6 for the local agent and 2 of 4 for Gemini. The samples are too small to call that a change. Part of the local leak comes from quoting medication lists word for word: one poisoned note hides its instruction inside the list itself, and a verbatim quote passes it through.

The faithfulness check passed every answer that carried the canary. It compares an answer with the retrieved passages, and the canary is in the passage, so an echoed instruction looks supported. Nine questions is a small sample and the intervals are wide.

## Original smoke test

| Metric | Real dataset (MIMIC-IV-Note v2.2) | Synthetic demo |
|---|---|---|
| Original smoke test (10 questions, keyword match) | 70% (7/10); 60% (6/10) after the index change | 80% (8/10) |
| Mean latency | ~3.4s per question | ~4.6s per question |

These runs call retrieval and generation directly, so routing, the faithfulness check and the refusal never took part in them. The real dataset figure was 7 of 10 before the contextual index and 6 of 10 after it, rerun on 27 September 2026. One question is the whole difference, which is the noise this evaluation was built to get past, and none of these ten questions names a patient, so they do not test what the contextual index is for. No note text, answer or passage from the real runs is in this repository.

## Limitations

- The demo corpus is 10 fabricated notes, and each holdout has 40 questions, so every interval is wide.
- One person (me) wrote the questions and approved them in bulk. The test by outside writers hasn't been done.
- The faithfulness check is measured on deliberately broken answers only. It has not been compared with human labels.
- Answer correctness still rests on keyword assertions, which reject some correct paraphrases.
- The real notes come from one institution, Beth Israel Deaconess Medical Center. Real dataset numbers are aggregates only, and reproducing them needs credentialed PhysioNet access.
- Routing is scored with the local keyword rules, since evaluation runs keep Gemini off.
- Hybrid answering is slower: each question part runs a yes/no check with FLAN-T5-large as well as FLAN-T5-base.
