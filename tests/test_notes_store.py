"""Regression checks for local note migration and conflict-safe phone sync."""

import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path

from bee.notes_store import apply_sync_changes, ensure_notes_schema, list_sync_notes


class NotesStoreTests(unittest.TestCase):
    def test_old_notebook_migrates_without_losing_pages(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "notes.sqlite3"
            with sqlite3.connect(database) as connection:
                connection.execute(
                    "CREATE TABLE notes (id INTEGER PRIMARY KEY, title TEXT, tags TEXT, content TEXT, created_at TEXT, updated_at TEXT)"
                )
                connection.execute(
                    "INSERT INTO notes VALUES (1,'Idea','work','<p>Keep this</p>','now','now')"
                )

            ensure_notes_schema(database)
            with sqlite3.connect(database) as connection:
                row = connection.execute(
                    "SELECT title,content,sync_id,revision FROM notes WHERE id=1"
                ).fetchone()

            self.assertEqual(row[:2], ("Idea", "<p>Keep this</p>"))
            self.assertTrue(row[2])
            self.assertEqual(row[3], 1)

    def test_stale_phone_edit_is_kept_as_a_conflict_copy(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "notes.sqlite3"
            ensure_notes_schema(database)
            note_id = uuid.uuid4().hex

            # First sync creates a page at revision one; the stale phone draft must not replace it.
            apply_sync_changes([{
                "id": note_id,
                "title": "Original",
                "tags": "",
                "content_html": "<p>PC version</p>",
                "base_revision": 0,
            }], path=database)
            stale_change = {
                "id": note_id,
                "title": "Phone draft",
                "tags": "",
                "content_html": "<p>Phone version</p>",
                "base_revision": 0,
            }
            apply_sync_changes([stale_change], path=database)
            # A retried request reuses the same conflict ID instead of creating duplicate pages.
            apply_sync_changes([stale_change], path=database)
            apply_sync_changes([{
                "id": note_id,
                "title": "Original",
                "tags": "",
                "content_html": "<p>PC version</p>",
                "base_revision": 0,
                "deleted": True,
            }], path=database)

            rows, total = list_sync_notes(path=database)
            self.assertEqual(total, 3)
            original = next(row for row in rows if row["id"] == note_id)
            conflicts = [row for row in rows if row["id"] != note_id]
            self.assertEqual(original["content_html"], "<p>PC version</p>")
            self.assertEqual(len(conflicts), 2)
            self.assertTrue(any("conflict copy" in row["title"] for row in conflicts))
            self.assertTrue(any("deletion conflict copy" in row["title"] for row in conflicts))
            self.assertTrue(any(row["content_html"] == "<p>Phone version</p>" for row in conflicts))
