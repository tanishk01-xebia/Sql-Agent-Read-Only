"""Settings: values from the .env file, file paths and agent limits."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# LLM
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

# Database API (the agent talks to this, never to the database directly)
API_URL = os.getenv("API_URL", "http://127.0.0.1:8001")

# Files
SYSTEM_PROMPT_PATH = BASE_DIR / "prompts" / "system_prompt.txt"

# Agent limits
MAX_ROWS = 50  # the API caps results at this many rows (shown in the UI note)
MAX_ATTEMPTS = 3  # tries per question before giving up on SQL errors


def load_system_prompt() -> str:
    """Read the system prompt from its text file."""
    return SYSTEM_PROMPT_PATH.read_text(encoding="utf-8")
