"""app.py - the Streamlit interface for Because.

Run locally:  streamlit run app.py
"""
import pandas as pd
import streamlit as st

from checker import DEFAULT_MODEL, AllModelsFailed, check_attempt, load_pack, make_client
from visualiser import KEPT, REMOVED, VisualiserError, build_steps, written_order

st.set_page_config(page_title="Because: checks your reasoning", page_icon="💭", layout="centered")

# How each of the four boxes is shown to the student.
BOX_STYLE = {
    "understood": ("success", "✅ Real understanding", "Right answer, and your reasoning holds up."),
    "right_answer_wrong_reason": ("warning", "⚠️ Right answer, wrong reason",
                                  "You picked the right option, but your reasoning shows a gap."),
    "slip": ("info", "🔧 Small slip", "Your reasoning is sound, but you picked a different option. Check your choice."),
    "misconception": ("error", "❌ Let's look at your thinking", "Your answer and your reasoning point to a misconception."),
}
CODE_LANGUAGE = {"python": "python", "sql": "sql"}
KEPT_COLOUR = "background-color: rgba(46, 160, 67, 0.18)"
REMOVED_COLOUR = "background-color: rgba(218, 54, 51, 0.15); color: rgba(128, 128, 128, 0.9)"
GROUP_SHADE = "background-color: rgba(100, 120, 255, 0.10)"


def styled(step):
    """Colour the table: kept rows green, removed rows red, and alternate shading per group."""
    table = step.table
    if step.status_column:
        def colour_row(row):
            colour = KEPT_COLOUR if row[step.status_column] == KEPT else REMOVED_COLOUR
            return [colour] * len(row)
        return table.style.apply(colour_row, axis=1)
    if step.clause == "GROUP BY" and "group" in table.columns:
        group_number = pd.factorize(table["group"].astype(str))[0]
        def shade_group(row):
            return [GROUP_SHADE if group_number[row.name] % 2 == 0 else ""] * len(row)
        return table.style.apply(shade_group, axis=1)
    return table


def md(text):
    """Escape * and _ so Markdown doesn't turn COUNT(*) into italics."""
    return text.replace("*", "\\*").replace("_", "\\_")


def show_steps(setup_sql, query, key):
    """Run a query stage by stage and let the student step through it."""
    try:
        steps = build_steps(setup_sql, query)
    except VisualiserError as e:
        st.error(md(str(e)))
        return
    run_order = [s.clause for s in steps]
    st.markdown(f"**Written as:** {' → '.join(written_order(query))}  \n**Runs as:** {' → '.join(run_order)}")

    labels = [f"{i}. {s.clause}" for i, s in enumerate(steps, start=1)]
    chosen = st.select_slider("Step", options=labels, value=labels[0], key=f"slider_{key}")
    step = steps[labels.index(chosen)]

    st.markdown(f"#### Step {labels.index(chosen) + 1} of {len(steps)}: {step.title}")
    st.code(step.code, language="sql")
    st.write(md(step.explanation))
    for note in step.notes:
        st.warning(f"⚠️ **Watch out:** {note.replace('*', chr(92) + '*')}")
    st.dataframe(styled(step), hide_index=True, width="stretch")
    if step.status_column:
        kept = int((step.table[step.status_column] == KEPT).sum())
        st.caption(f"{kept} kept, {len(step.table) - kept} removed.")
    else:
        st.caption(f"{len(step.table)} row(s). Empty cells are NULL.")


# ---------- loading (cached so it only happens once) ----------
@st.cache_data
def get_pack():
    return load_pack()


@st.cache_resource
def get_client():
    return make_client(st.secrets["GEMINI_API_KEY"])


pack = get_pack()
model = st.secrets.get("GEMINI_MODEL", DEFAULT_MODEL)

# Remembered between clicks: each question's latest result, and every attempt made.
if "results" not in st.session_state:
    st.session_state.results = {}
if "attempts" not in st.session_state:
    st.session_state.attempts = []


# ---------- sidebar: choose a topic and a question ----------
with st.sidebar:
    mode = st.radio("Mode", ["Practice questions", "SQL playground"], horizontal=True)
    if mode == "SQL playground":
        st.caption("Type any SELECT query and watch it run one stage at a time.")
    st.header("Practice")
    topic = st.selectbox("Topic", pack["packs"], format_func=lambda p: p["name"], disabled=mode == "SQL playground")
    question = st.radio(
        "Question",
        topic["questions"],
        format_func=lambda q: f"{q['concept']}",
    )
    st.caption(f"Attempts this session: {len(st.session_state.attempts)}")


# ---------- SQL playground ----------
if mode == "SQL playground":
    st.title("SQL playground")
    st.caption("SQL doesn't run in the order you write it. Type a query and watch each stage happen.")
    dataset_name = st.selectbox("Sample tables", list(pack["datasets"].keys()))
    dataset = pack["datasets"][dataset_name]
    st.caption(dataset["description"])
    with st.expander("See the tables"):
        st.code(dataset["setup_sql"], language="sql")
    default = {"shop": "SELECT customer, COUNT(*) AS orders\nFROM orders\nWHERE amount > 40\nGROUP BY customer\nHAVING COUNT(*) >= 2\nORDER BY orders DESC;",
               "school": "SELECT COUNT(*), COUNT(phone)\nFROM students;"}.get(dataset_name, "")
    query = st.text_area("Your query", value=default, height=170, key=f"playground_{dataset_name}")
    if st.button("Run step by step", type="primary") or query:
        show_steps(dataset["setup_sql"], query, key=f"playground_{dataset_name}")
    st.stop()


# ---------- main area ----------
st.title("Because")
st.caption("Pick an answer, then tell us **why**. We check your reasoning, not just your answer.")

st.subheader(question["concept"])
st.write(question["question"])
if question.get("code"):
    st.code(question["code"], language=CODE_LANGUAGE.get(topic["id"], "text"))

if question.get("visualiser"):
    dataset = pack["datasets"][question["visualiser"]["dataset"]]
    with st.expander("See the tables this question uses"):
        st.caption(dataset["description"])
        st.code(dataset["setup_sql"], language="sql")

with st.form(key=f"form_{question['id']}"):
    letters = list(question["options"].keys())
    chosen = st.radio(
        "Your answer",
        letters,
        index=None,
        format_func=lambda letter: f"{letter}.  {question['options'][letter]}",
    )
    reason = st.text_area(
        "Because…",
        placeholder="Explain why you chose this answer, in your own words.",
        height=110,
    )
    submitted = st.form_submit_button("Check my reasoning", type="primary")

if submitted:
    if chosen is None:
        st.warning("Pick an answer first.")
    elif len(reason.strip()) < 10:
        st.warning("Write a little more about *why*. A sentence is enough.")
    else:
        with st.spinner("Reading your reasoning…"):
            try:
                result = check_attempt(get_client(), model, question, chosen, reason.strip())
            except AllModelsFailed:
                st.error("The AI service is very busy right now. Please try again in a minute.")
                st.stop()
        result["chosen"] = chosen
        result["reason"] = reason.strip()
        st.session_state.results[question["id"]] = result
        st.session_state.attempts.append(result)

# ---------- show the result for this question ----------
result = st.session_state.results.get(question["id"])
if result:
    kind, heading, summary = BOX_STYLE[result["box"]]
    getattr(st, kind)(f"**{heading}**  \n{summary}")

    col1, col2 = st.columns(2)
    col1.metric("Your answer", "Correct" if result["answer_correct"] else "Not correct")
    col2.metric("Your reasoning", "Sound" if result["reasoning_sound"] else "Has a gap")

    if result["misconception_label"]:
        st.markdown(f"**What your reasoning shows:** {result['misconception_label']}")
        if result["evidence"]:
            st.markdown(f"> *\"{result['evidence']}\"*")

    st.write(result["feedback"])

    if result["follow_up"]:
        st.info(f"🤔 **Think about this:** {result['follow_up']}")
        st.caption("Have another go: change your answer or your reason above and check again.")

    if not result["reasoning_sound"] or not result["answer_correct"]:
        with st.expander("I'm stuck: show the explanation"):
            st.markdown(f"**Answer:** {question['correct_option']}")
            st.write(question["correct_reasoning"])

    # ---------- watch SQL run (only after an attempt, so it can't be used to find the answer) ----------
    if question.get("visualiser"):
        st.divider()
        st.subheader("▶ Watch it run step by step")
        dataset = pack["datasets"][question["visualiser"]["dataset"]]
        options_are_queries = all(text.strip().upper().startswith("SELECT") for text in question["options"].values())
        if options_are_queries:
            pick = st.radio("Which query?", list(question["options"].keys()), horizontal=True,
                            index=list(question["options"].keys()).index(result["chosen"]),
                            format_func=lambda letter: f"Option {letter}", key=f"pick_{question['id']}")
            query_to_show = question["options"][pick]
        else:
            query_to_show = question["visualiser"]["query"]
        show_steps(dataset["setup_sql"], query_to_show, key=question["id"])
