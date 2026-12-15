"""SQLite database initialization and connection helpers."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "expenses.db"
DEFAULT_MONTHLY_BUDGET_PAISE = 500000  # ₹5,000.00


def get_db_path(db_path: Optional[str] = None) -> Path:
    """Resolve the SQLite database file path."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("EXPENSES_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Create a configured SQLite connection with Row factory enabled."""
    resolved_path = get_db_path(db_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: Optional[str] = None) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success, rolls back on error, and closes."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[str] = None) -> None:
    """Initialize SQLite schema and seed default budget settings."""
    with db_session(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
                category TEXT NOT NULL,
                expense_date TEXT NOT NULL,
                description TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_expenses_date_id
            ON expenses (expense_date DESC, id DESC);
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_expenses_category
            ON expenses (category);
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS budget_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                monthly_budget_paise INTEGER NOT NULL DEFAULT 500000
            );
            """
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO budget_settings (id, monthly_budget_paise)
            VALUES (1, ?);
            """,
            (DEFAULT_MONTHLY_BUDGET_PAISE,),
        )
