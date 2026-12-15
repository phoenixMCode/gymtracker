from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    app_host: str
    app_port: int
    display_timezone: str
    database_path: Path
    media_path: Path
    ollama_base_url: str
    database_url: str = ""

    @property
    def database_target(self) -> str | Path:
        return self.database_url or self.database_path


def get_settings() -> Settings:
    return Settings(
        app_host=os.getenv("APP_HOST", "127.0.0.1"),
        app_port=int(os.getenv("APP_PORT", "8000")),
        display_timezone=os.getenv("DISPLAY_TIMEZONE", "UTC"),
        database_path=Path(os.getenv("DATABASE_PATH", "data/gymserver.sqlite3")),
        media_path=Path(os.getenv("MEDIA_PATH", "media")),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        database_url=os.getenv("DATABASE_URL", ""),
    )
