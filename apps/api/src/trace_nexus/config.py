from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # extra="ignore": the shared .env also holds frontend variables such as VITE_API_BASE_URL.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = ""
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    etherscan_api_key: str = ""
    # Replay: every Etherscan call returns its disk copy when one exists, whatever its age.
    etherscan_replay: bool = False
    app_secret: str = ""
    cors_origins: str = ""
    llm_mode: Literal["mock", "live"] = "mock"


settings = Settings()
