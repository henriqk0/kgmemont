"""Application configuration from environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from .env file."""

    neo4j_uri: str = "neo4j+s://b68ab656.databases.neo4j.io"
    neo4j_username: str = "b68ab656"
    neo4j_password: str = "HDenyFU65ljK7YmM9GgQjPs_UE6MUmeJzhtIwv-Bbns"
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    domain_id: str = "agent-memory"
    session_strategy: str = "per_conversation"
    backend_port: int = 8000
    frontend_port: int = 3000









    model_config = {"env_file": "../.env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
