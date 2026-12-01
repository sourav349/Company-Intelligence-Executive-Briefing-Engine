from __future__ import annotations

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR = DATA_DIR / "uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Signal Stack — Company Intelligence & Executive Briefing Engine"
    database_url: str = f"sqlite:///{DATA_DIR / 'signal_stack.db'}"

    # Free-tier LLM provider keys (all optional; configurable via .env or Settings UI)
    llm_provider: str = "auto"  # auto | gemini | groq | openrouter | ollama | fallback
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    openrouter_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct:free"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"

    # Crawler politeness & safety settings
    crawler_user_agent: str = "SignalStackBot/1.0 (+https://github.com/signal-stack; respectful public monitoring)"
    crawler_timeout_seconds: float = 12.0
    crawler_domain_delay_seconds: float = 0.8
    crawler_max_pages_per_research: int = 5


settings = Settings()

# Runtime mutable overrides (populated from DB settings / Settings API without needing restart)
runtime_llm_config: dict[str, str] = {
    "llm_provider": os.getenv("LLM_PROVIDER", settings.llm_provider),
    "gemini_api_key": os.getenv("GEMINI_API_KEY", settings.gemini_api_key),
    "gemini_model": os.getenv("GEMINI_MODEL", settings.gemini_model),
    "groq_api_key": os.getenv("GROQ_API_KEY", settings.groq_api_key),
    "groq_model": os.getenv("GROQ_MODEL", settings.groq_model),
    "openrouter_api_key": os.getenv("OPENROUTER_API_KEY", settings.openrouter_api_key),
    "openrouter_model": os.getenv("OPENROUTER_MODEL", settings.openrouter_model),
    "ollama_base_url": os.getenv("OLLAMA_BASE_URL", settings.ollama_base_url),
    "ollama_model": os.getenv("OLLAMA_MODEL", settings.ollama_model),
}
