"""Thin OpenAI wrapper: one place for the model id and the request shape."""
import json
import os
from pathlib import Path

from openai import OpenAI

# GPT 5.6 Luna. Confirm the exact id with `python -I pipeline/mine.py --models`.
MODEL = "gpt-5.6-luna"
MAX_OUTPUT_TOKENS = 8000


def client() -> OpenAI:
    """Uses OPENAI_API_KEY from the environment, else from a gitignored .env."""
    env = Path(__file__).resolve().parent.parent / ".env"
    if "OPENAI_API_KEY" not in os.environ and env.exists():
        for line in env.read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "OPENAI_API_KEY":
                os.environ["OPENAI_API_KEY"] = value.strip().strip('"').strip("'")
    return OpenAI()


def chat_body(system: str, user: str, schema: dict) -> dict:
    """Request body for /v1/chat/completions, shared by sync and batch calls.
    The system prompt comes first and never changes, so OpenAI's automatic
    prompt caching can reuse it across letters."""
    return {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "quotes", "strict": True, "schema": schema},
        },
        "max_completion_tokens": MAX_OUTPUT_TOKENS,
    }


def parse(message_content: str) -> dict:
    return json.loads(message_content)
