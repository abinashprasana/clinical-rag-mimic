Corpus demo, 40 questions. Rates with 95% Wilson intervals. Routing is offline keyword rules (Gemini disabled); openFDA is stubbed.

| measure | result |
|---|---|
| Answer correctness (answer questions) | 10/23 = 43% [26%, 63%] |
| Refusal accuracy (unanswerable questions) | 5/5 = 100% [57%, 100%] |
| Routing accuracy (clarify and FDA questions) | 12/12 = 100% [76%, 100%] |
|   of which clarify | 8/8 = 100% [68%, 100%] |
|   of which FDA label lookup | 4/4 = 100% [51%, 100%] |

| category | correct |
|---|---|
| ambiguous | 8/8 = 100% [68%, 100%] |
| discharge_followup | 0/2 = 0% [0%, 66%] |
| fda_dosage | 4/4 = 100% [51%, 100%] |
| medication_list | 4/6 = 67% [30%, 90%] |
| multi_section | 1/2 = 50% [9%, 91%] |
| negation | 1/3 = 33% [6%, 79%] |
| single_fact | 4/10 = 40% [17%, 69%] |
| unanswerable | 5/5 = 100% [57%, 100%] |

| faithfulness gate | count |
|---|---|
| drafts checked | 28 |
| passed on first check | 28 |
| retried | 0 |
| retry produced a different draft | 0 |
| answerable questions refused by the gate | 0 |
| outcome: clarified | 8 |
| outcome: fda_card | 4 |
| outcome: model_refusal | 7 |
| outcome: shown | 21 |
