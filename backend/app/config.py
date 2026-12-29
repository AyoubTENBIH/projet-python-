from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    """Lit la configuration depuis le fichier .env."""

    database_url: str = "postgresql+psycopg://sublytic:sublytic@127.0.0.1:5437/sublytic"

    whatsapp_engine_url: str = "http://127.0.0.1:3002"
    whatsapp_engine_token: str = "sublytic-whatsapp"
    whatsapp_delay_seconds: float = 4.0
    whatsapp_max_per_hour: int = 50

    ai_api_key: str = ""
    ai_base_url: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()


def save_env_value(name: str, value: str) -> None:
    """Écrit une variable dans .env sans renvoyer sa valeur."""
    if "\n" in value or "\r" in value:
        raise ValueError("Valeur de configuration invalide")
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    prefix = name + "="
    replaced = False
    next_lines = []
    for line in lines:
        if line.startswith(prefix):
            next_lines.append(prefix + value)
            replaced = True
        else:
            next_lines.append(line)
    if not replaced:
        if next_lines and next_lines[-1] != "":
            next_lines.append("")
        next_lines.append(prefix + value)
    ENV_PATH.write_text("\n".join(next_lines) + "\n", encoding="utf-8")
