from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AURUM Intelligence"
    app_version: str = "0.2.0"
    environment: str = "production"
    twelve_data_api_key: str = ""
    market_symbol: str = "XAU/USD"
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    aurum_scheduler_token: str = ""
    signal_state_path: str = "/tmp/aurum_signal_state.sqlite3"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
