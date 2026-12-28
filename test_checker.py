"""test_checker.py - quick manual check that the API key works and the checker gives sensible results.

Run:  python test_checker.py           (lists the models your key can use)
      python test_checker.py ping      (sends "say hi" to each model in the chain, no schema)
      python test_checker.py run       (runs the checker on 3 example attempts)
"""
import sys
import time
import tomllib
from pathlib import Path

from checker import DEFAULT_MODEL, FALLBACK_MODELS, all_questions, check_attempt, load_pack, make_client

secrets = tomllib.loads(Path(".streamlit/secrets.toml").read_text(encoding="utf-8"))
client = make_client(secrets["GEMINI_API_KEY"])
model = secrets.get("GEMINI_MODEL", DEFAULT_MODEL)

if len(sys.argv) < 2:
    print("Models your key can use for generateContent:")
    for m in client.models.list():
        if "generateContent" in (m.supported_actions or []):
            print("  ", m.name.removeprefix("models/"))
    sys.exit()

if sys.argv[1] == "ping":
    for name in [model] + [m for m in FALLBACK_MODELS if m != model]:
        start = time.time()
        try:
            reply = client.models.generate_content(model=name, contents="Reply with just the word: hi")
            print(f"OK    {name:24} {time.time() - start:5.1f}s  -> {(reply.text or '').strip()[:30]}")
        except Exception as e:
            print(f"FAIL  {name:24} {time.time() - start:5.1f}s  -> {type(e).__name__}: {str(e)[:120]}")
    sys.exit()

questions = {q["id"]: q for _, q in all_questions(load_pack())}
examples = [
    # (question id, chosen option, reason, what we expect)
    ("sql1", "B", "HAVING filters the groups after GROUP BY, and WHERE runs before grouping so it can't use COUNT.", "understood"),
    ("sql1", "B", "Because HAVING is just another way of writing WHERE, they do the same thing.", "right_answer_wrong_reason"),
    ("py1", "A", "b = a makes a copy of the list, so changing b doesn't affect a.", "misconception (py1_m1)"),
]

print(f"Using model: {model}\n")
for qid, option, reason, expected in examples:
    result = check_attempt(client, model, questions[qid], option, reason)
    print(f"{qid} | chose {option} | expected: {expected} | model: {result['model_used']}")
    print(f"  box: {result['box']} | misconception: {result['misconception_id']} ({result['misconception_label']})")
    print(f"  evidence: {result['evidence']}")
    print(f"  feedback: {result['feedback']}")
    print(f"  follow-up: {result['follow_up']}\n")
