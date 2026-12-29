"""run_eval.py - measures how well the checker agrees with hand-labelled student answers.

Run from the project folder:
    python eval/run_eval.py                          (uses GEMINI_MODEL from secrets.toml)
    python eval/run_eval.py --model gemini-3.8-flash (compare another model)

Writes eval/results_<model>.md (summary tables) and eval/results_<model>.csv (every case).
"""
import argparse
import csv
import json
import sys
import time
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from checker import DEFAULT_MODEL, AllModelsFailed, all_questions, check_attempt, load_pack, make_client  # noqa: E402

BOXES = ["understood", "right_answer_wrong_reason", "slip", "misconception"]
SHORT = {"understood": "Understood", "right_answer_wrong_reason": "Right ans, wrong reason",
         "slip": "Slip", "misconception": "Misconception"}

parser = argparse.ArgumentParser()
parser.add_argument("--model", help="model to test (default: GEMINI_MODEL from secrets.toml)")
parser.add_argument("--delay", type=float, default=4.0, help="seconds between calls, to stay under free-tier rate limits")
args = parser.parse_args()

secrets = tomllib.loads((ROOT / ".streamlit" / "secrets.toml").read_text(encoding="utf-8"))
model = args.model or secrets.get("GEMINI_MODEL", DEFAULT_MODEL)
client = make_client(secrets["GEMINI_API_KEY"])
questions = {q["id"]: q for _, q in all_questions(load_pack())}
cases = json.loads((ROOT / "eval" / "test_answers.json").read_text(encoding="utf-8"))

print(f"Evaluating {len(cases)} cases with {model}\n")
rows = []
for i, case in enumerate(cases, start=1):
    start = time.time()
    try:
        r = check_attempt(client, model, questions[case["question_id"]], case["option"], case["reason"])
        box, mis, used = r["box"], r["misconception_id"], r["model_used"]
    except AllModelsFailed as e:
        box, mis, used = "ERROR", "ERROR", str(e).splitlines()[-1]
    seconds = time.time() - start
    box_ok = box == case["expected_box"]
    mis_ok = mis == case["expected_misconception"]
    rows.append({**case, "got_box": box, "got_misconception": mis, "box_correct": box_ok,
                 "misconception_correct": mis_ok, "seconds": round(seconds, 1), "model_used": used})
    mark = "OK  " if box_ok and mis_ok else ("BOX " if box_ok else "MISS")
    print(f"{mark} {case['id']} {case['question_id']:5} expected {case['expected_box']}/{case['expected_misconception']}"
          f"  got {box}/{mis}  ({seconds:.1f}s, {used})")
    if i < len(cases):
        time.sleep(args.delay)

# ---------- summary ----------
n = len(rows)
box_acc = sum(r["box_correct"] for r in rows) / n
listed = [r for r in rows if r["expected_misconception"] not in ("none", "other")]
listed_acc = sum(r["misconception_correct"] for r in listed) / len(listed) if listed else 0
lucky = [r for r in rows if r["expected_box"] == "right_answer_wrong_reason"]
lucky_caught = sum(r["got_box"] == "right_answer_wrong_reason" for r in lucky)
sound = [r for r in rows if r["expected_box"] in ("understood", "slip")]
false_alarms = sum(r["got_box"] not in ("understood", "slip") for r in sound)
avg_seconds = sum(r["seconds"] for r in rows) / n
used_models = Counter(r["model_used"] for r in rows)

matrix = {e: Counter() for e in BOXES}
for r in rows:
    matrix[r["expected_box"]][r["got_box"]] += 1
got_cols = BOXES + (["ERROR"] if any(r["got_box"] == "ERROR" for r in rows) else [])

lines = [
    f"# Evaluation results: {model}",
    "",
    f"{n} hand-labelled student answers across {len({r['question_id'] for r in rows})} questions.",
    "",
    "| Measure | Result |",
    "|---|---|",
    f"| Box correct (all 4 boxes) | **{box_acc:.0%}** ({sum(r['box_correct'] for r in rows)}/{n}) |",
    f"| Listed misconception identified exactly | **{listed_acc:.0%}** ({sum(r['misconception_correct'] for r in listed)}/{len(listed)}) |",
    f"| 'Right answer, wrong reason' caught | **{lucky_caught}/{len(lucky)}** |",
    f"| Sound reasoning wrongly flagged as flawed | **{false_alarms}/{len(sound)}** |",
    f"| Average time per answer | {avg_seconds:.1f} s |",
    f"| Models that answered | {', '.join(f'{m} ({c})' for m, c in used_models.items())} |",
    "",
    "## Confusion matrix (rows = expected, columns = what the checker said)",
    "",
    "| Expected \\ Got | " + " | ".join(SHORT.get(c, c) for c in got_cols) + " |",
    "|---|" + "---|" * len(got_cols),
]
for e in BOXES:
    lines.append(f"| **{SHORT[e]}** | " + " | ".join(str(matrix[e][c]) for c in got_cols) + " |")
misses = [r for r in rows if not (r["box_correct"] and r["misconception_correct"])]
lines += ["", f"## Cases the checker got wrong or only partly right ({len(misses)})", ""]
if misses:
    lines += ["| Case | Question | Student's reason | Expected | Got |", "|---|---|---|---|---|"]
    for r in misses:
        lines.append(f"| {r['id']} | {r['question_id']} | {r['reason']} | {r['expected_box']} / {r['expected_misconception']} "
                     f"| {r['got_box']} / {r['got_misconception']} |")
else:
    lines.append("None.")

safe = model.replace("/", "_")
md_path = ROOT / "eval" / f"results_{safe}.md"
md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
with open(ROOT / "eval" / f"results_{safe}.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)

print("\n" + "\n".join(lines[4:12]))
print(f"\nSaved {md_path.relative_to(ROOT)} and the CSV next to it.")
