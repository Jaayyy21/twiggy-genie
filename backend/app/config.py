from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """All configuration comes from environment variables (or a local .env file)."""

    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    database_url: str
    data_dir: Path = REPO_ROOT / "data"
    # The only website whose browser code may call this API (CORS).
    web_origin: str = "http://localhost:3000"

    # The address clients use for this API. MCP rejects requests made to any other host.
    public_url: str = "http://localhost:8000"

    # Set by Render. Shows which version is live, and ties eval results to a commit.
    render_git_commit: str = "local"

    # The port this server listens on. The agent calls its own /mcp through it.
    port: int = 8000

    # The chat model and the one used when it fails. Providers are listed in app/agent/llm.py.
    # provider:model, best first. Each has its own free daily quota.
    llm_models: str = (
        "gemini:gemini-3.5-flash-lite,gemini:gemini-3.1-flash-lite,groq:qwen/qwen3.8-27b"
    )
    gemini_api_key: str = ""
    groq_api_key: str = ""
    llm_retry_seconds: float = 2
    llm_silence_seconds: float = 10  # a model usually starts to answer in 1 to 3 seconds
    max_tool_calls: int = 8
    turn_timeout_seconds: float = 90

    # Delivery estimate: straight-line distance x road factor, at a steady speed.
    road_factor: float = 1.3
    travel_speed_kmh: float = 25

    # Order simulator: 1 is real time, 5 means a 30-minute delivery takes 6 minutes.
    sim_speed: float = 5
    ticker_seconds: float = 2

    token_days: int = 30

    # A confirmation_id is valid this long. Totals above reconfirm_above need a second yes.
    confirmation_minutes: int = 10
    reconfirm_above: int = 2000

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, url: str) -> str:
        # Neon hands out "postgresql://..."; SQLAlchemy needs the driver named explicitly.
        return url.replace("postgresql://", "postgresql+psycopg://", 1)


settings = Settings()
