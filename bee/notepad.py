"""Local, auto-saving rich notes for Bee's desktop companion."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt, QStandardPaths, QTimer
from PySide6.QtGui import QTextBlockFormat, QTextCharFormat, QTextCursor, QTextListFormat
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .shared import apply_pixel_ui


class NotesWindow(QDialog):
    """A small Notion-inspired notebook stored locally on this computer."""

    def __init__(self, parent=None):
        super().__init__(
            parent,
            Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setWindowTitle("Bee Notes")
        self.setMinimumSize(760, 520)
        self.resize(960, 680)
        self.setStyleSheet(
            "QDialog { background:#0b0c0d; color:#eee9df; }"
            "QWidget#notesSidebar { background:#111213; border-right:1px solid #2d2c28; }"
            "QListWidget { background:transparent; border:0; outline:0; }"
            "QListWidget::item { padding:8px; border-radius:5px; }"
            "QListWidget::item:selected { background:#28251e; color:#e7c46f; }"
            "QTextEdit { border:0; background:#0b0c0d; padding:14px; font-size:14px; }"
            "QPushButton { min-height:28px; padding:3px 9px; }"
        )
        self.database_path = Path(
            QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
        ) / "bee-notes.sqlite3"
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_database()
        self.page_id = None
        self._loading_page = False

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        sidebar = QWidget()
        sidebar.setObjectName("notesSidebar")
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(9, 10, 9, 10)
        side.setSpacing(8)
        brand = QLabel("BEE NOTES")
        brand.setStyleSheet("color:#d5aa55; font-weight:700; letter-spacing:1px;")
        side.addWidget(brand)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search notes…")
        self.search.textChanged.connect(self.refresh_pages)
        side.addWidget(self.search)
        self.pages = QListWidget()
        self.pages.currentItemChanged.connect(self.select_page)
        side.addWidget(self.pages, 1)
        page_actions = QHBoxLayout()
        add_page = QPushButton("+ New page")
        add_page.clicked.connect(self.new_page)
        page_actions.addWidget(add_page)
        self.delete_page_button = QPushButton("Delete")
        self.delete_page_button.clicked.connect(self.delete_page)
        page_actions.addWidget(self.delete_page_button)
        side.addLayout(page_actions)
        splitter.addWidget(sidebar)

        editor_side = QWidget()
        editor_layout = QVBoxLayout(editor_side)
        editor_layout.setContentsMargins(14, 8, 10, 8)
        editor_layout.setSpacing(8)
        self.title = QLineEdit()
        self.title.setPlaceholderText("Untitled")
        self.title.setStyleSheet("font-size:23px; font-weight:700; border:0; background:transparent;")
        self.title.textChanged.connect(self.queue_save)
        editor_layout.addWidget(self.title)
        self.tags = QLineEdit()
        self.tags.setPlaceholderText("Add tags, separated by commas")
        self.tags.textChanged.connect(self.queue_save)
        editor_layout.addWidget(self.tags)

        toolbar = QHBoxLayout()
        self.heading = QComboBox()
        self.heading.addItems(("Text", "Heading 1", "Heading 2", "Heading 3"))
        self.heading.currentIndexChanged.connect(self.apply_heading)
        toolbar.addWidget(self.heading)
        for label, shortcut, action in (
            ("B", "Bold", self.toggle_bold),
            ("I", "Italic", self.toggle_italic),
            ("U", "Underline", self.toggle_underline),
            ("• List", "Bulleted list", self.insert_bullets),
            ("1. List", "Numbered list", self.insert_numbered),
            ("☐ Task", "Checklist item", self.insert_task),
            ("Code", "Code text", self.insert_code),
            ("Link", "Add link", self.insert_link),
            ("Table", "Insert table", self.insert_table),
            ("—", "Divider", self.insert_divider),
        ):
            button = QPushButton(label)
            button.setToolTip(shortcut)
            button.clicked.connect(action)
            toolbar.addWidget(button)
        editor_layout.addLayout(toolbar)
        self.editor = QTextEdit()
        self.editor.setPlaceholderText("Write, plan, collect ideas, or make a checklist…")
        self.editor.textChanged.connect(self.queue_save)
        editor_layout.addWidget(self.editor, 1)
        self.save_status = QLabel("Saved on this device")
        self.save_status.setStyleSheet("color:#8d8a82; font-size:10px;")
        editor_layout.addWidget(self.save_status)
        splitter.addWidget(editor_side)
        splitter.setSizes((235, 725))
        root.addWidget(splitter, 1)

        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(450)
        self.save_timer.timeout.connect(self.save_page)
        self.refresh_pages()
        apply_pixel_ui(self)

    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def _initialize_database(self):
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL DEFAULT '',
                    tags TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )"""
            )

    def refresh_pages(self, _text=None, select_id=None):
        self.save_page()
        query = self.search.text().strip()
        with self._connect() as connection:
            if query:
                pattern = f"%{query}%"
                rows = connection.execute(
                    "SELECT id,title FROM notes WHERE title LIKE ? OR tags LIKE ? OR content LIKE ? ORDER BY updated_at DESC",
                    (pattern, pattern, pattern),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT id,title FROM notes ORDER BY updated_at DESC"
                ).fetchall()
        previous_id = select_id if select_id is not None else self.page_id
        self.pages.blockSignals(True)
        self.pages.clear()
        selected_row = None
        for note_id, title in rows:
            item = QListWidgetItem(title.strip() or "Untitled")
            item.setData(Qt.ItemDataRole.UserRole, note_id)
            self.pages.addItem(item)
            if note_id == previous_id:
                selected_row = self.pages.count() - 1
        if selected_row is None and self.pages.count():
            selected_row = 0
        self.pages.setCurrentRow(selected_row if selected_row is not None else -1)
        self.pages.blockSignals(False)
        item = self.pages.currentItem()
        if item:
            self.select_page(item)
        else:
            self.page_id = None
            self._loading_page = True
            self.title.clear()
            self.tags.clear()
            self.editor.clear()
            self._loading_page = False
            self.save_status.setText("No matching pages" if query else "Create a page to get started")
            self._set_editor_enabled(False)

    def select_page(self, current, _previous=None):
        if current is None:
            return
        self.save_page()
        self.page_id = current.data(Qt.ItemDataRole.UserRole)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT title,tags,content FROM notes WHERE id=?", (self.page_id,)
            ).fetchone()
        if row is None:
            return
        self._loading_page = True
        self.title.setText(row[0])
        self.tags.setText(row[1])
        self.editor.setHtml(row[2])
        self._loading_page = False
        self.save_status.setText("Saved on this device")
        self._set_editor_enabled(True)

    def _set_editor_enabled(self, enabled):
        self.title.setEnabled(enabled)
        self.tags.setEnabled(enabled)
        self.editor.setEnabled(enabled)
        self.delete_page_button.setEnabled(enabled)

    def queue_save(self, *_args):
        if self._loading_page or self.page_id is None:
            return
        self.save_status.setText("Saving…")
        self.save_timer.start()

    def save_page(self):
        if self._loading_page or self.page_id is None:
            return
        self.save_timer.stop()
        from datetime import datetime, timezone

        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as connection:
            connection.execute(
                "UPDATE notes SET title=?, tags=?, content=?, updated_at=? WHERE id=?",
                (
                    self.title.text().strip() or "Untitled",
                    self.tags.text().strip(),
                    self.editor.toHtml(),
                    stamp,
                    self.page_id,
                ),
            )
        self.save_status.setText("Saved on this device")
        current = self.pages.currentItem()
        if current and current.data(Qt.ItemDataRole.UserRole) == self.page_id:
            current.setText(self.title.text().strip() or "Untitled")

    def new_page(self):
        self.save_page()
        from datetime import datetime, timezone

        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO notes(title,created_at,updated_at) VALUES(?,?,?)",
                ("Untitled", stamp, stamp),
            )
            new_id = cursor.lastrowid
        self.refresh_pages(select_id=new_id)
        self.title.setFocus()
        self.title.selectAll()

    def delete_page(self):
        if self.page_id is None:
            return
        answer = QMessageBox.question(
            self,
            "Delete note?",
            "Delete this page and its contents? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        with self._connect() as connection:
            connection.execute("DELETE FROM notes WHERE id=?", (self.page_id,))
        self.page_id = None
        self.refresh_pages()

    def _merge_char_format(self, char_format):
        cursor = self.editor.textCursor()
        cursor.mergeCharFormat(char_format)
        self.editor.mergeCurrentCharFormat(char_format)

    def toggle_bold(self):
        char_format = QTextCharFormat()
        is_bold = self.editor.currentCharFormat().fontWeight() >= 700
        char_format.setFontWeight(400 if is_bold else 700)
        self._merge_char_format(char_format)

    def toggle_italic(self):
        char_format = QTextCharFormat()
        char_format.setFontItalic(not self.editor.currentCharFormat().fontItalic())
        self._merge_char_format(char_format)

    def toggle_underline(self):
        char_format = QTextCharFormat()
        char_format.setFontUnderline(not self.editor.currentCharFormat().fontUnderline())
        self._merge_char_format(char_format)

    def apply_heading(self, index):
        if self._loading_page or not self.editor.isEnabled():
            return
        cursor = self.editor.textCursor()
        block_format = QTextBlockFormat()
        block_format.setHeadingLevel(index)
        cursor.mergeBlockFormat(block_format)
        char_format = QTextCharFormat()
        sizes = (14, 25, 20, 17)
        char_format.setFontPointSize(sizes[index])
        char_format.setFontWeight(700 if index else 400)
        cursor.mergeCharFormat(char_format)
        self.editor.setTextCursor(cursor)

    def insert_bullets(self):
        self.editor.textCursor().createList(QTextListFormat.Style.ListDisc)

    def insert_numbered(self):
        self.editor.textCursor().createList(QTextListFormat.Style.ListDecimal)

    def insert_task(self):
        self.editor.textCursor().insertText("☐ ")

    def insert_code(self):
        char_format = QTextCharFormat()
        char_format.setFontFamily("Cascadia Mono")
        char_format.setBackground(Qt.GlobalColor.darkGray)
        char_format.setForeground(Qt.GlobalColor.white)
        self._merge_char_format(char_format)

    def insert_link(self):
        url, accepted = QInputDialog.getText(self, "Add link", "URL:")
        if not accepted or not url.strip():
            return
        char_format = QTextCharFormat()
        char_format.setAnchor(True)
        char_format.setAnchorHref(url.strip())
        char_format.setForeground(Qt.GlobalColor.yellow)
        char_format.setFontUnderline(True)
        self._merge_char_format(char_format)

    def insert_table(self):
        cursor = self.editor.textCursor()
        cursor.insertTable(3, 3)

    def insert_divider(self):
        self.editor.textCursor().insertHtml("<hr style='border:0;border-top:1px solid #5a4724;'>")

    def closeEvent(self, event):
        self.save_page()
        super().closeEvent(event)
