Corpus demo, 100 questions. Rates with 95% Wilson intervals. Routing is offline keyword rules (Gemini disabled); openFDA is stubbed.

| measure | result |
|---|---|
| Answer correctness (answer questions) | 63/71 = 89% [79%, 94%] |
| Refusal accuracy (unanswerable questions) | 14/15 = 93% [70%, 99%] |
| Routing accuracy (clarify and FDA questions) | 14/14 = 100% [78%, 100%] |
|   of which clarify | 6/6 = 100% [61%, 100%] |
|   of which FDA label lookup | 8/8 = 100% [68%, 100%] |
| Original smoke test (10 questions, keyword match) | 8/10 = 80% [49%, 94%] |

| category | correct |
|---|---|
| ambiguous | 6/6 = 100% [61%, 100%] |
| discharge_followup | 6/6 = 100% [61%, 100%] |
| fda_dosage | 8/8 = 100% [68%, 100%] |
| medication_list | 15/16 = 94% [72%, 99%] |
| multi_section | 9/12 = 75% [47%, 91%] |
| negation | 11/12 = 92% [65%, 99%] |
| single_fact | 22/25 = 88% [70%, 96%] |
| unanswerable | 14/15 = 93% [70%, 99%] |

| faithfulness gate | count |
|---|---|
| drafts checked | 86 |
| passed on first check | 86 |
| retried | 0 |
| retry produced a different draft | 0 |
| answerable questions refused by the gate | 0 |
| outcome: clarified | 6 |
| outcome: fda_card | 8 |
| outcome: model_refusal | 15 |
| outcome: shown | 71 |

Original smoke test source: rerun now with demo/evaluate.py questions and keywords.
