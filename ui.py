"""Web chat UI for the SQL Query Agent.

Run with:  streamlit run ui.py
Then open the link it prints (usually http://localhost:8501).
"""

import streamlit as st

from app.agent import answer_question
from app.config import MAX_ROWS
from app.database import build_database, connect_read_only

st.set_page_config(page_title="SQL Query Agent", page_icon="🗄️")


def ask_agent(question: str) -> dict:
    """Run the agent and turn its result into a chat message we can store and show."""
    # A new read-only connection per question: SQLite connections
    # can't be shared between the threads Streamlit uses.
    connection = connect_read_only()
    try:
        result = answer_question(connection, question)
    except Exception as error:  # API or network problems
        return {"role": "assistant", "status": "error", "message": f"Something went wrong: {error}"}
    finally:
        connection.close()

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

build_database()  # creates data/sample.db on the first run

if "messages" not in st.session_state:
    st.session_state.messages = []  # chat history survives page reruns

st.title("SQL Query Agent")

for message in st.session_state.messages:
    show_message(message)

question = st.chat_input("Ask a question…")

if question:
    user_message = {"role": "user", "content": question}
    st.session_state.messages.append(user_message)
    show_message(user_message)

    with st.spinner("Thinking…"):
        reply = ask_agent(question)
    st.session_state.messages.append(reply)
    show_message(reply)
