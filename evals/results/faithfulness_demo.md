No human labels match these generation records, so agreement with human labels is not reported (python -m evals.label_tool records them).

SYNTHETIC CORRUPTION (never blended with the human label numbers). Source answers: drafts the check passed (no human labels used).

| corruption | detected by the gate |
|---|---|
| number_swap_absent | 45/45 = 100% [92%, 100%] |
| number_swap_in_context | 35/45 = 78% [64%, 87%] |
| insert_fact | 86/86 = 100% [96%, 100%] |
| drop_negation | 18/18 = 100% [82%, 100%] |
| add_drug | 26/26 = 100% [87%, 100%] |
| swap_drug | 26/26 = 100% [87%, 100%] |
| refusal_then_claim | 86/86 = 100% [96%, 100%] |
| flip_word | 15/38 = 39% [26%, 55%] |
