"""app.py - the Streamlit interface for Because.

Run locally:  streamlit run app.py
"""
import streamlit as st

from checker import DEFAULT_MODEL, AllModelsFailed, check_attempt, load_pack, make_client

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
    st.header("Practice")
    topic = st.selectbox("Topic", pack["packs"], format_func=lambda p: p["name"])
    question = st.radio(
        "Question",
        topic["questions"],
        format_func=lambda q: f"{q['concept']}",
    )
    st.caption(f"Attempts this session: {len(st.session_state.attempts)}")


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
