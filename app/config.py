import os
from dataclasses import dataclass

def _ids(raw):
    return {int(x.strip()) for x in raw.split(",") if x.strip()} if raw.strip() else set()

@dataclass(frozen=True)
class Settings:
    telegram_token: str
    groq_api_key: str
    openrouter_api_key: str
    database_url: str | None
    groq_model: str
    openrouter_model: str
    allowed_user_ids: set[int]
    history_limit: int

def load_settings():
    return Settings(
        telegram_token=os.environ["TELEGRAM_TOKEN"],
        groq_api_key=os.environ["GROQ_API_KEY"],
        openrouter_api_key=os.environ["OPENROUTER_API_KEY"],
        database_url=os.getenv("DATABASE_URL") or None,
        groq_model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        openrouter_model=os.getenv("OPENROUTER_MODEL", "openrouter/free"),
        allowed_user_ids=_ids(os.getenv("ALLOWED_USER_IDS", "")),
        history_limit=int(os.getenv("HISTORY_LIMIT", "12")),
    )
