from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AURUM Intelligence"
    app_version: str = "0.2.0"
    environment: str = "production"
    twelve_data_api_key: str = ""
    market_symbol: str = "XAU/USD"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
