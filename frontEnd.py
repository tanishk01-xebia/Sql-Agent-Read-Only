"""Web chat UI for the SQL Query Agent.

Run with:  streamlit run frontEnd.py
Then open the link it prints (usually http://localhost:8501).
"""

import streamlit as st

from app.agent import MAX_CONSECUTIVE_ERRORS, answer_question
from app.config import MAX_ROWS

st.set_page_config(page_title="SQL Query Agent", page_icon="🗄️")


def ask_agent(question: str) -> dict:
    """Run the agent and turn its result into a chat message we can store and show."""
    try:
        result = answer_question(question, st.session_state.chat)
    except Exception as error:  # API or network problems
        return {"role": "assistant", "status": "error", "message": f"Something went wrong: {error}"}

    return {
        "role": "assistant",
        "status": result.status,
        "message": result.message,
        "sql": result.sql,
        "rows": [dict(zip(result.columns, row)) for row in result.rows],
        "truncated": result.truncated,
    }


def show_message(message: dict) -> None:
    """Draw one chat message (yours or the agent's)."""
    with st.chat_message(message["role"]):
        if message["role"] == "user":
            st.markdown(message["content"])
            return

        if message.get("sql"):
            st.code(message["sql"], language="sql")

        if message["status"] == "ok":
            if message["rows"]:
                st.dataframe(message["rows"], hide_index=True)
            else:
                st.write("No rows found.")
            if message["truncated"]:
                st.caption(f"Showing the first {MAX_ROWS} rows.")
        else:
            st.write(message["message"])


# ---------- Page ----------

if "messages" not in st.session_state:
    st.session_state.messages = []  # what we draw on the page, survives reruns
    st.session_state.chat = []  # what the model sees: earlier questions and its replies

st.title("SQL Query Agent")

for message in st.session_state.messages:
    show_message(message)

if "errors_in_a_row" not in st.session_state:
    st.session_state.errors_in_a_row = 0

session_stopped = st.session_state.errors_in_a_row >= MAX_CONSECUTIVE_ERRORS
if session_stopped:
    st.error(f"Session stopped: {MAX_CONSECUTIVE_ERRORS} errors in a row. Check your setup, then reload the page to start again.")

question = st.chat_input("Ask a question…", disabled=session_stopped)

if question and not session_stopped:
    user_message = {"role": "user", "content": question}
    st.session_state.messages.append(user_message)
    show_message(user_message)

    with st.spinner("Thinking…"):
        reply = ask_agent(question)
    st.session_state.messages.append(reply)
    show_message(reply)

    if reply["status"] in ("error", "failed"):
        st.session_state.errors_in_a_row += 1
    else:
        st.session_state.errors_in_a_row = 0
    if st.session_state.errors_in_a_row >= MAX_CONSECUTIVE_ERRORS:
        st.rerun()  # redraw so the input is disabled and the stop notice shows
