# Evaluation results: gemini-3.8-flash

31 hand-labelled student answers across 12 questions.

| Measure | Result |
|---|---|
| Box correct (all 4 boxes) | **90%** (28/31) |
| Listed misconception identified exactly | **94%** (16/17) |
| 'Right answer, wrong reason' caught | **5/5** |
| Sound reasoning wrongly flagged as flawed | **2/10** |
| Average time per answer | 12.8 s |
| Models that answered | gemini-3.5-flash-lite (25), gemini-3.8-flash (4), gemini-3.5-flash: 504 DEADLINE_EXCEEDED - Deadline expired before operation could complete. (1), gemini-3.6-flash (1) |

## Confusion matrix (rows = expected, columns = what the checker said)

| Expected \ Got | Understood | Right ans, wrong reason | Slip | Misconception | ERROR |
|---|---|---|---|---|---|
| **Understood** | 8 | 0 | 0 | 0 | 0 |
| **Right ans, wrong reason** | 0 | 5 | 0 | 0 | 0 |
| **Slip** | 0 | 0 | 0 | 2 | 0 |
| **Misconception** | 0 | 0 | 0 | 15 | 1 |

## Cases the checker got wrong or only partly right (4)

| Case | Question | Student's reason | Expected | Got |
|---|---|---|---|---|
| t10 | py2 | range(1, 5) counts from 1 up to and including 5. | misconception / py2_m1 | ERROR / ERROR |
| t12 | py3 | // is floor division so 7 // 2 is 3, and / always gives a float so 7 / 2 is 3.5. | slip / none | misconception / other |
| t20 | db1 | Primary keys should always be made of two columns. | right_answer_wrong_reason / other | right_answer_wrong_reason / db1_m1 |
| t28 | sql4 | GROUP BY makes one row per customer, and there are 4 different customers. | slip / none | misconception / other |
