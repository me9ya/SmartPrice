"""Конфигурация приложения SmartPrice (Агрегатор цен)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
IMAGES_DIR = ASSETS_DIR / "images"
ENV_PATH = (Path(sys.executable).parent if getattr(sys, "frozen", False) else BASE_DIR) / ".env"

DEMO_MODE = "--demo" in sys.argv
APP_DIR = ENV_PATH.parent
if DEMO_MODE:
    ENV_PATH = APP_DIR / ".env.demo"

load_dotenv(ENV_PATH)


@dataclass
class AppConfig:
    database_url: str
    ai_provider: str
    ai_api_key: str
    ai_model: str
    ai_base_url: str
    app_theme: str


def load_config() -> AppConfig:
    load_dotenv(ENV_PATH, override=True)
    database_url = os.getenv("DATABASE_URL", "postgresql+psycopg2://postgres@localhost:5432/agregator")
    if DEMO_MODE:
        from dotenv import dotenv_values
        from sqlalchemy.engine import make_url
        original = dotenv_values(APP_DIR / ".env").get("DATABASE_URL") or database_url
        url = make_url(original)
        if url.database == "smartprice_defense":
            raise ValueError("Выберите отдельную основную базу для демонстрации")
        database_url = url.set(database="smartprice_defense").render_as_string(hide_password=False)
    return AppConfig(
        database_url=database_url,
        ai_provider="local" if DEMO_MODE else os.getenv("AI_PROVIDER", "local").strip().lower(),
        ai_api_key=os.getenv("AI_API_KEY", "").strip(),
        ai_model=os.getenv("AI_MODEL", "gpt-4o-mini").strip(),
        ai_base_url=os.getenv("AI_BASE_URL", "").strip(),
        app_theme=os.getenv("APP_THEME", "dark").strip().lower(),
    )


def save_env_values(updates: dict[str, str]) -> None:
    """Обновляет или добавляет ключи в .env файле без потери комментариев."""
    lines: list[str] = []
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines()

    remaining = dict(updates)
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in remaining:
            new_lines.append(f"{key}={remaining.pop(key)}")
        else:
            new_lines.append(line)

    for key, value in remaining.items():
        new_lines.append(f"{key}={value}")

    ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    load_dotenv(ENV_PATH, override=True)
