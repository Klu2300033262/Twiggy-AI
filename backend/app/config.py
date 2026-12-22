import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


def _default_mcp_server_url() -> str:
    port = os.getenv("PORT", "").strip() or "8000"
    return f"http://127.0.0.1:{port}/mcp"


class Settings(BaseSettings):
    app_name: str = "Twiggy Genie API"
    app_env: str = "development"
    database_url: str = "postgresql+psycopg://twiggy:twiggy@localhost:5432/twiggy_genie"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    jwt_secret_key: str = "dev-insecure-change-me-in-env-at-least-32-chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    confirmation_ttl_seconds: int = 300
    high_value_threshold_paise: int = 200000
    sim_placed_seconds: int = 5
    sim_accepted_seconds: int = 5
    sim_preparing_seconds: int = 15
    sim_out_for_delivery_seconds: int = 20

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    mcp_server_url: str = Field(default_factory=_default_mcp_server_url)
    agent_max_tool_calls: int = 12
    agent_max_iterations: int = 15
    agent_timeout_seconds: int = 60

    model_config = SettingsConfigDict(
        env_file=(".env", str(ROOT_ENV)),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
