from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Lit la configuration depuis le fichier .env."""

    database_url: str = "postgresql+psycopg://sublytic:sublytic@127.0.0.1:5437/sublytic"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
