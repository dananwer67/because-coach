# Evaluation results: gemini-3.5-flash-lite

31 hand-labelled student answers across 12 questions.

| Measure | Result |
|---|---|
| Box correct (all 4 boxes) | **100%** (31/31) |
| Listed misconception identified exactly | **100%** (18/18) |
| 'Right answer, wrong reason' caught | **5/5** |
| Sound reasoning wrongly flagged as flawed | **0/10** |
| Average time per answer | 3.4 s |
| Models that answered | gemini-3.5-flash-lite (27), gemini-3.6-flash (4) |

## Confusion matrix (rows = expected, columns = what the checker said)

| Expected \ Got | Understood | Right ans, wrong reason | Slip | Misconception |
|---|---|---|---|---|
| **Understood** | 8 | 0 | 0 | 0 |
| **Right ans, wrong reason** | 0 | 5 | 0 | 0 |
| **Slip** | 0 | 0 | 2 | 0 |
| **Misconception** | 0 | 0 | 0 | 16 |

## Cases the checker got wrong or only partly right (1)

| Case | Question | Student's reason | Expected | Got |
|---|---|---|---|---|
| t07 | py1 | append adds 4 to the end of the list. | right_answer_wrong_reason / other | right_answer_wrong_reason / py1_m1 |
