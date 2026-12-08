"""Functions that talk to the Groq model and turn a question into SQL."""

import re

from groq import Groq
from groq.types.chat import ChatCompletionMessageParam

from app.config import GROQ_API_KEY, MODEL, load_system_prompt

if not GROQ_API_KEY:
    raise RuntimeError("GROQ_API_KEY is missing. Add it to the .env file.")

client = Groq(api_key=GROQ_API_KEY)
SYSTEM_PROMPT = load_system_prompt()

# Special replies the model uses instead of SQL (see prompts/system_prompt.txt)
NOT_ALLOWED = "NOT_ALLOWED"
NOT_AVAILABLE = "NOT_AVAILABLE"

# gpt-oss "thinks" before answering, and that reasoning counts toward this limit.
MAX_COMPLETION_TOKENS = 2048

# How many earlier messages (question + reply = 2) are sent to the model as context
MAX_HISTORY_MESSAGES = 10

# Finds a ```sql ... ``` block anywhere in the reply
FENCED_BLOCK = re.compile(r"```[a-zA-Z]*\s*\n?(.*?)```", re.DOTALL)


class ModelReplyError(Exception):
    """The model's reply was empty or cut off, so there is no query to run."""


def start_conversation(question: str, schema: str, chat: list) -> list[ChatCompletionMessageParam]:
    """Messages for the model: system prompt + schema, the earlier chat, then the new question."""
    return [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n\nDatabase schema:\n{schema}"},
        *chat[-MAX_HISTORY_MESSAGES:],
        {"role": "user", "content": f"Question: {question}"},
    ]


def add_error_feedback(messages: list[ChatCompletionMessageParam], failed_sql: str, error: str) -> None:
    """Tell the model its query failed, so the next attempt can fix it."""
    if failed_sql:  # an empty reply has nothing to show back
        messages.append({"role": "assistant", "content": failed_sql})
    messages.append(
        {"role": "user", "content": f"That attempt failed with this error:\n{error}\nFix it and reply with the corrected query only."}
    )


def generate_sql(messages: list[ChatCompletionMessageParam]) -> str:
    """Send the conversation to the model and return its reply (SQL, NOT_ALLOWED or NOT_AVAILABLE).

    Raises ModelReplyError if the reply is empty or was cut off by the token limit.
    """
    completion = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=0.1,  # low temperature = more consistent SQL
        max_completion_tokens=MAX_COMPLETION_TOKENS,
        top_p=1,
        reasoning_effort="medium",
        stream=True,
        stop=None,
    )

    parts = []
    finish_reason = None
    for chunk in completion:
        if not chunk.choices:  # some stream chunks carry only metadata
            continue
        choice = chunk.choices[0]
        parts.append(choice.delta.content or "")
        finish_reason = choice.finish_reason or finish_reason

    if finish_reason == "length":
        raise ModelReplyError("The model ran out of tokens before finishing its reply.")
    reply = clean_sql("".join(parts))
    if not reply:
        raise ModelReplyError("The model returned an empty reply.")
    return reply


def clean_sql(reply: str) -> str:
    """Pull the SQL out of the reply, removing ```sql fences even if there is text around them."""
    match = FENCED_BLOCK.search(reply)
    if match:
        return match.group(1).strip()
    return reply.strip()
