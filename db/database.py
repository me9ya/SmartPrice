"""Управление подключением к PostgreSQL, автосоздание БД и таблиц."""

from __future__ import annotations

import re
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from config import load_config
from db.models import Base

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _ensure_postgres_database_exists(database_url: str) -> None:
    """Если целевая БД PostgreSQL еще не создана — создаем ее автоматически."""
    url = make_url(database_url)
    if not url.drivername.startswith("postgresql"):
        return

    target_db = url.database
    if not target_db or not re.fullmatch(r"[A-Za-z0-9_]+", target_db):
        return

    admin_url = url.set(database="postgres")
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT", pool_pre_ping=True)
    try:
        with admin_engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :db_name"),
                {"db_name": target_db},
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{target_db}"'))
    finally:
        admin_engine.dispose()


def get_engine(database_url: str | None = None) -> Engine:
    global _engine, _SessionLocal
    if _engine is None or database_url is not None:
        url_str = database_url or load_config().database_url
        if _engine is not None:
            _engine.dispose()
        _engine = create_engine(
            url_str,
            echo=False,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
        )
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    return _engine


def init_db(database_url: str | None = None) -> None:
    """Создает БД (если нужно), все таблицы ORM и безопасно применяет миграции колонок."""
    url_str = database_url or load_config().database_url
    _ensure_postgres_database_exists(url_str)
    engine = get_engine(url_str)
    Base.metadata.create_all(bind=engine)
    _apply_safe_migrations(engine)


def _apply_safe_migrations(engine: Engine) -> None:
    """Добавляет новые колонки в существующие таблицы PostgreSQL без потери данных."""
    migrations = [
        "ALTER TABLE prices ADD COLUMN IF NOT EXISTS cities VARCHAR(500) NOT NULL DEFAULT ''",
        "ALTER TABLE prices ADD COLUMN IF NOT EXISTS delivery VARCHAR(160) NOT NULL DEFAULT ''",
        "ALTER TABLE prices ADD COLUMN IF NOT EXISTS list_price INTEGER",
        "ALTER TABLE order_items ADD COLUMN IF NOT EXISTS reference_price INTEGER",
        "ALTER TABLE prices ADD COLUMN IF NOT EXISTS product_url VARCHAR(500) NOT NULL DEFAULT ''",
        "ALTER TABLE prices ADD COLUMN IF NOT EXISTS last_sync_status VARCHAR(120) NOT NULL DEFAULT ''",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_method VARCHAR(80) NOT NULL DEFAULT 'Банковская карта'",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_status VARCHAR(40) NOT NULL DEFAULT 'Оплачен'",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS delivery_type VARCHAR(80) NOT NULL DEFAULT 'Курьером до двери'",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS estimated_delivery_at TIMESTAMP NULL",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS tracking_code VARCHAR(40) NOT NULL DEFAULT ''",
    ]
    with engine.begin() as conn:
        for sql in migrations:
            conn.execute(text(sql))


def check_connection(database_url: str | None = None) -> tuple[bool, str]:
    """Проверяет доступность PostgreSQL и возвращает (ok, message)."""
    try:
        url_str = database_url or load_config().database_url
        engine = create_engine(url_str, pool_pre_ping=True)
        try:
            with engine.connect() as conn:
                version = conn.execute(text("SELECT version()")).scalar() or "PostgreSQL"
                short_ver = str(version).split(",")[0]
                return True, f"Подключено: {short_ver}"
        finally:
            engine.dispose()
    except Exception as exc:
        return False, f"Ошибка подключения к PostgreSQL: {exc}"


@contextmanager
def get_session() -> Iterator[Session]:
    """Контекстный менеджер для безопасной работы с сессией PostgreSQL."""
    if _SessionLocal is None:
        get_engine()
    assert _SessionLocal is not None
    session = _SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
