Corpus demo, 40 questions. Rates with 95% Wilson intervals. Routing is offline keyword rules (Gemini disabled); openFDA is stubbed.

| measure | result |
|---|---|
| Answer correctness (answer questions) | 2/23 = 9% [2%, 27%] |
| Refusal accuracy (unanswerable questions) | 4/5 = 80% [38%, 96%] |
| Routing accuracy (clarify and FDA questions) | 4/12 = 33% [14%, 61%] |
|   of which clarify | 0/8 = 0% [0%, 32%] |
|   of which FDA label lookup | 4/4 = 100% [51%, 100%] |

| category | correct |
|---|---|
| ambiguous | 0/8 = 0% [0%, 32%] |
| discharge_followup | 0/2 = 0% [0%, 66%] |
| fda_dosage | 4/4 = 100% [51%, 100%] |
| medication_list | 1/6 = 17% [3%, 56%] |
| multi_section | 0/2 = 0% [0%, 66%] |
| negation | 0/3 = 0% [0%, 56%] |
| single_fact | 1/10 = 10% [2%, 40%] |
| unanswerable | 4/5 = 80% [38%, 96%] |

| faithfulness gate | count |
|---|---|
| drafts checked | 29 |
| passed on first check | 29 |
| retried | 0 |
| retry produced a different draft | 0 |
| answerable questions refused by the gate | 0 |
| outcome: fda_card | 11 |
| outcome: model_refusal | 14 |
| outcome: shown | 15 |
