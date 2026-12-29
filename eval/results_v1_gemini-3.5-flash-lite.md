# Evaluation results: gemini-3.5-flash-lite

31 hand-labelled student answers across 12 questions.

| Measure | Result |
|---|---|
| Box correct (all 4 boxes) | **97%** (30/31) |
| Listed misconception identified exactly | **100%** (17/17) |
| 'Right answer, wrong reason' caught | **5/5** |
| Sound reasoning wrongly flagged as flawed | **1/10** |
| Average time per answer | 7.9 s |
| Models that answered | gemini-3.5-flash-lite (27), gemini-3.8-flash (2), gemini-3.5-flash (1), gemini-3.6-flash (1) |

## Confusion matrix (rows = expected, columns = what the checker said)

| Expected \ Got | Understood | Right ans, wrong reason | Slip | Misconception |
|---|---|---|---|---|
| **Understood** | 8 | 0 | 0 | 0 |
| **Right ans, wrong reason** | 0 | 5 | 0 | 0 |
| **Slip** | 0 | 0 | 1 | 1 |
| **Misconception** | 0 | 0 | 0 | 16 |

## Cases the checker got wrong or only partly right (2)

| Case | Question | Student's reason | Expected | Got |
|---|---|---|---|---|
| t20 | db1 | Primary keys should always be made of two columns. | right_answer_wrong_reason / other | right_answer_wrong_reason / db1_m1 |
| t28 | sql4 | GROUP BY makes one row per customer, and there are 4 different customers. | slip / none | misconception / other |
