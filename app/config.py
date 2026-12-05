"""Settings: values from the .env file, file paths and agent limits."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# LLM
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

# Files
SYSTEM_PROMPT_PATH = BASE_DIR / "prompts" / "system_prompt.txt"
SQL_FILE_PATH = BASE_DIR / "data" / "sample_db.sql"  # source data (SQL script)
DB_PATH = BASE_DIR / "data" / "sample.db"  # SQLite database built from it

# Agent limits
MAX_ROWS = 50  # results are capped at this many rows
MAX_ATTEMPTS = 3  # tries per question before giving up on SQL errors


def load_system_prompt() -> str:
    """Read the system prompt from its text file."""
    return SYSTEM_PROMPT_PATH.read_text(encoding="utf-8")
