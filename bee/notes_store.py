"""Shared local notes storage and conflict-safe phone synchronization."""

from __future__ import annotations

import hashlib
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QStandardPaths

MAX_SYNC_NOTE_CHARS = 100_000
MAX_SYNC_BATCH = 50


def notes_database_path() -> Path:
    """Use the OS app-data folder so notes survive app upgrades and stay private."""
    return Path(
        QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    ) / "bee-notes.sqlite3"


def connect_notes(path: Path | None = None) -> sqlite3.Connection:
    database_path = path or notes_database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=8)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    return connection


def ensure_notes_schema(path: Path | None = None) -> None:
    """Migrate the first desktop notes format in place without losing pages."""
    with connect_notes(path) as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL DEFAULT '',
                tags TEXT NOT NULL DEFAULT '',
                content TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                sync_id TEXT,
                revision INTEGER NOT NULL DEFAULT 1,
                deleted_at TEXT
            )"""
        )
        existing = {row[1] for row in connection.execute("PRAGMA table_info(notes)")}
        # Additive columns preserve notebooks created by earlier Bee versions.
        for name, definition in (
            ("sync_id", "TEXT"),
            ("revision", "INTEGER NOT NULL DEFAULT 1"),
            ("deleted_at", "TEXT"),
        ):
            if name not in existing:
                connection.execute(f"ALTER TABLE notes ADD COLUMN {name} {definition}")
        for row in connection.execute("SELECT id FROM notes WHERE sync_id IS NULL OR sync_id='' "):
            connection.execute(
                "UPDATE notes SET sync_id=? WHERE id=?", (uuid.uuid4().hex, row["id"])
            )
        connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_notes_sync_id ON notes(sync_id)")


def list_sync_notes(offset: int = 0, limit: int = 50, path: Path | None = None) -> tuple[list[dict], int]:
    ensure_notes_schema(path)
    offset = max(0, min(int(offset), 100_000))
    limit = max(1, min(int(limit), MAX_SYNC_BATCH))
    with connect_notes(path) as connection:
        total = connection.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
        rows = connection.execute(
            "SELECT sync_id,title,tags,content,revision,updated_at,deleted_at "
            # Sync pagination must not shift pages when an edit changes updated_at.
            "FROM notes ORDER BY sync_id ASC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return ([
        {
            "id": row["sync_id"],
            "title": row["title"],
            "tags": row["tags"],
            "content_html": row["content"],
            "revision": row["revision"],
            "updated_at": row["updated_at"],
            "deleted_at": row["deleted_at"] or "",
        }
        for row in rows
    ], total)


def apply_sync_changes(changes: list[dict], path: Path | None = None) -> dict:
    """Apply an Android batch; stale edits become separate pages, never overwrites."""
    if not isinstance(changes, list) or len(changes) > MAX_SYNC_BATCH:
        raise ValueError(f"Send up to {MAX_SYNC_BATCH} changed notes at a time.")
    ensure_notes_schema(path)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    accepted = []
    conflicts = []
    with connect_notes(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        for note in changes:
            if not isinstance(note, dict):
                raise ValueError("Each note change must be an object.")
            sync_id = note.get("id")
            try:
                sync_id = uuid.UUID(str(sync_id)).hex
            except (ValueError, AttributeError, TypeError) as error:
                raise ValueError("A note has an invalid sync ID.") from error
            title = note.get("title", "Untitled")
            tags = note.get("tags", "")
            content = note.get("content_html", "")
            base_revision = note.get("base_revision", 0)
            deleted = note.get("deleted", False) is True
            if (
                not isinstance(title, str) or len(title) > 300
                or not isinstance(tags, str) or len(tags) > 2_000
                or not isinstance(content, str) or len(content) > MAX_SYNC_NOTE_CHARS
                or not isinstance(base_revision, int) or base_revision < 0
            ):
                raise ValueError("A note is too long or has invalid fields.")
            existing = connection.execute(
                "SELECT id,title,tags,content,revision,deleted_at FROM notes WHERE sync_id=?",
                (sync_id,),
            ).fetchone()
            if existing is None:
                if deleted:
                    continue
                connection.execute(
                    "INSERT INTO notes(title,tags,content,created_at,updated_at,sync_id,revision) "
                    "VALUES(?,?,?,?,?,?,1)",
                    (title or "Untitled", tags, content, now, now, sync_id),
                )
                accepted.append(sync_id)
                continue

            remote_deleted = bool(existing["deleted_at"])
            same_content = (
                existing["title"] == (title or "Untitled")
                and existing["tags"] == tags
                and existing["content"] == content
                and remote_deleted == deleted
            )
            if same_content:
                accepted.append(sync_id)
            elif base_revision == existing["revision"]:
                connection.execute(
                    "UPDATE notes SET title=?,tags=?,content=?,revision=revision+1,updated_at=?,deleted_at=? WHERE sync_id=?",
                    (title or "Untitled", tags, content, now, now if deleted else None, sync_id),
                )
                accepted.append(sync_id)
            else:
                # Stable conflict IDs make a retried phone request idempotent.
                draft_fingerprint = f"{title}\0{tags}\0{content}"
                digest = hashlib.sha256(draft_fingerprint.encode("utf-8")).hexdigest()
                conflict_id = uuid.uuid5(
                    uuid.NAMESPACE_URL, f"bee-note-conflict:{sync_id}:{base_revision}:{digest}:{deleted}"
                ).hex
                # A stale deletion is a conflict too: keep its content as a visible
                # recovery copy instead of silently deleting or discarding a newer page.
                suffix = "deletion conflict copy" if deleted else "conflict copy"
                connection.execute(
                    "INSERT OR IGNORE INTO notes(title,tags,content,created_at,updated_at,sync_id,revision) "
                    "VALUES(?,?,?,?,?,?,1)",
                    (f"{title or 'Untitled'} · {suffix}", tags, content, now, now, conflict_id),
                )
                conflicts.append(conflict_id)
                accepted.append(sync_id)
    return {"accepted": accepted, "conflicts": conflicts}
