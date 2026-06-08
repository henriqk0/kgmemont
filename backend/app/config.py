"""Application configuration from environment variables."""

import logging
from pathlib import Path

from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Application settings loaded from .env file."""

    neo4j_uri: str = ""
    neo4j_username: str = ""
    neo4j_password: str = ""
    neo4j_database: str = "neo4j"
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    api_key: str = ""
    domain_id: str = "agent-memory"
    session_strategy: str = "per_conversation"
    backend_port: int = 8000
    frontend_port: int = 3000
    llm_provider: str = "ollama"
    llm_model: str = "llama3.2"
    llm_api_base: str = "http://localhost:11434"

    model_config = {"env_file": str(_PROJECT_ROOT / ".env"), "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
logger.warning(
    "Config loaded — root=%s neo4j_uri=[%s] neo4j_username=[%s]",
    _PROJECT_ROOT,
    settings.neo4j_uri,
    settings.neo4j_username,
)
