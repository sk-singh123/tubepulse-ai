"""Versioned SQL migrations for the SQLite store.

Files are applied in name order, each once, inside a transaction, and recorded
in schema_migrations. Never edit a file that has shipped; add a new one.
"""

from pathlib import Path
import sqlite3
import time

FOLDER = Path(__file__).parent


def pending(applied: set[str]) -> list[Path]:
    return [p for p in sorted(FOLDER.glob("*.sql")) if p.stem not in applied]


def migrate(connection: sqlite3.Connection) -> list[str]:
    """Apply missing migrations on a raw sqlite3 connection. Returns what was applied."""
    connection.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at REAL)"
    )
    applied = {row[0] for row in connection.execute("SELECT version FROM schema_migrations")}
    done = []
    for path in pending(applied):
        # executescript() commits first, so wrap the file in our own transaction.
        try:
            connection.executescript(
                "BEGIN;\n"
                + path.read_text(encoding="utf-8")
                + f"\nINSERT INTO schema_migrations VALUES ('{path.stem}', {time.time()});\nCOMMIT;"
            )
        except sqlite3.Error as exc:
            connection.execute("ROLLBACK") if connection.in_transaction else None
            raise RuntimeError(
                f"Database migration {path.name} failed ({exc}). The database was left at the "
                "previous version; restore a backup or fix the file and restart."
            ) from exc
        done.append(path.stem)
    return done
