from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # extra="ignore": the shared .env also holds frontend variables such as VITE_API_BASE_URL.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = ""
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    etherscan_api_key: str = ""
    app_secret: str = ""  # signs login tokens
    # Demo sign-in (contract 4.3); a user with an empty password can't sign in.
    demo_analyst_password: str = ""
    demo_viewer_password: str = ""
    cors_origins: str = ""
    llm_mode: Literal["mock", "live"] = "mock"
    ingestion_enabled: bool = True  # the every-minute background loop; off in tests
    # replay: Etherscan responses come only from the disk cache in raw_data_dir/etherscan.
    ingestion_mode: Literal["live", "replay"] = "live"
    raw_data_dir: Path = Path("data/raw")
    knowledge_dir: Path = Path("data/knowledge")  # RAG documents, ingested into pgvector


settings = Settings()
