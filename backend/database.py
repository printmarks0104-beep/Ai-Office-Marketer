"""SQLite + SQLAlchemy 2.x database management, WAL mode, and atomic backup/restore."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from backend.config import AppSettings, get_settings
from backend.models.tables import Base

SAFE_BACKUP_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+\.db$")


def create_db_engine(settings: AppSettings) -> Engine:
    settings.ensure_directories()
    engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.close()

    return engine


class DatabaseManager:
    """Encapsulates engine, sessions, schema initialization, and backup/restore."""

    def __init__(self, settings: AppSettings | None = None):
        self.settings = settings or get_settings()
        self.engine = create_db_engine(self.settings)
        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

    def init_db(self) -> None:
        Base.metadata.create_all(bind=self.engine)

    def get_session(self) -> Generator[Session, None, None]:
        session = self.SessionLocal()
        try:
            yield session
        finally:
            session.close()

    def check_integrity(self) -> bool:
        with self.engine.connect() as conn:
            result = conn.execute(text("PRAGMA integrity_check;")).scalar()
            return result == "ok"

    def backup_database(self, label: str | None = None) -> dict:
        """Create a transactionally consistent SQLite backup using sqlite3.backup."""
        self.settings.ensure_directories()
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safe_label = re.sub(r"[^A-Za-z0-9_-]", "", label or "manual")[:32] or "manual"
        filename = f"agency_backup_{timestamp}_{safe_label}.db"
        dest_path = (self.settings.backups_dir / filename).resolve()

        if dest_path.parent != self.settings.backups_dir.resolve():
            raise ValueError("Invalid backup destination path.")

        with sqlite3.connect(str(self.settings.db_path)) as src_conn:
            with sqlite3.connect(str(dest_path)) as dst_conn:
                src_conn.backup(dst_conn)

        return {
            "filename": filename,
            "size_bytes": dest_path.stat().st_size,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

    def list_backups(self) -> list[dict]:
        self.settings.ensure_directories()
        backups = []
        for path in sorted(self.settings.backups_dir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True):
            stat = path.stat()
            backups.append(
                {
                    "filename": path.name,
                    "size_bytes": stat.st_size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                }
            )
        return backups

    def restore_database(self, filename: str) -> dict:
        """Validate backup integrity and restore safely into the active database."""
        if not SAFE_BACKUP_NAME_RE.match(filename):
            raise ValueError("Invalid backup filename.")

        backup_path = (self.settings.backups_dir / filename).resolve()
        if backup_path.parent != self.settings.backups_dir.resolve() or not backup_path.exists():
            raise FileNotFoundError(f"Backup file not found: {filename}")

        # Verify integrity of backup file before touching active DB
        with sqlite3.connect(str(backup_path)) as check_conn:
            res = check_conn.execute("PRAGMA integrity_check;").fetchone()
            if not res or res[0] != "ok":
                raise ValueError("Backup file failed SQLite integrity check.")

        # Create pre-restore safety snapshot
        safety_backup = self.backup_database(label="pre_restore")

        # Dispose pooled connections before overwriting via sqlite3 backup API
        self.engine.dispose()
        with sqlite3.connect(str(backup_path)) as src_conn:
            with sqlite3.connect(str(self.settings.db_path)) as dst_conn:
                src_conn.backup(dst_conn)

        # Verify restored DB integrity
        if not self.check_integrity():
            raise RuntimeError("Restored database failed integrity verification.")

        return {
            "restored_from": filename,
            "safety_snapshot": safety_backup["filename"],
            "integrity": "ok",
            "restored_at": datetime.now(timezone.utc).isoformat(),
        }
