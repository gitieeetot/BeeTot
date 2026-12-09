"""Local, auto-saving rich notes for Bee's desktop companion."""

from __future__ import annotations

import uuid
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextListFormat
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

from .notes_store import connect_notes, ensure_notes_schema, notes_database_path


class NotesEditor(QTextEdit):
    """Rich editor with click-to-toggle task boxes for quick checklist updates."""

    def mousePressEvent(self, event):
        # Only clicks near the first checklist symbol toggle it; the rest of the page
        # keeps normal QTextEdit selection and cursor behavior.
        if event.button() == Qt.MouseButton.LeftButton:
            cursor = self.cursorForPosition(event.position().toPoint())
            block = cursor.block()
            text = block.text()
            if text.startswith(("☐ ", "☑ ")) and cursor.positionInBlock() <= 2:
                cursor.setPosition(block.position())
                cursor.movePosition(QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor)
                cursor.insertText("☑" if text.startswith("☐ ") else "☐")
                self.setTextCursor(cursor)
                event.accept()
                return
        super().mousePressEvent(event)


class NotesWindow(QDialog):
    """A small Notion-inspired notebook stored locally on this computer."""

    def __init__(self, parent=None):
        super().__init__(
            parent,
            Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setWindowTitle("Bee Notes")
        self.setMinimumSize(820, 560)
        self.resize(1120, 760)
        self.setStyleSheet(
            "QDialog { background:#0b0c0d; color:#eee9df; }"
            "QWidget#notesSidebar { background:#111213; border-right:1px solid #2d2c28; }"
            "QListWidget { background:transparent; border:0; outline:0; }"
            "QListWidget::item { padding:8px; border-radius:5px; }"
            "QListWidget::item:selected { background:#28251e; color:#e7c46f; }"
            "QTextEdit { border:0; background:#0b0c0d; padding:14px; font-size:14px; }"
            "QPushButton { min-height:28px; padding:3px 9px; }"
        )
        self.database_path = notes_database_path()
        self._initialize_database()
        self.page_id = None
        self.current_revision = 0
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
        subtitle = QLabel("Your private idea workspace")
        subtitle.setStyleSheet("color:#858b96; font-size:9pt;")
        side.addWidget(subtitle)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search pages, tags, content…")
        self.search.textChanged.connect(self.refresh_pages)
        side.addWidget(self.search)
        self.view_filter = QComboBox()
        self.view_filter.addItems(("All pages", "Recently edited", "Checklists"))
        self.view_filter.currentIndexChanged.connect(self.refresh_pages)
        side.addWidget(self.view_filter)
        self.pages = QListWidget()
        self.pages.currentItemChanged.connect(self.select_page)
        side.addWidget(self.pages, 1)
        page_actions = QHBoxLayout()
        add_page = QPushButton("＋  New page")
        add_page.setObjectName("primaryAction")
        add_page.clicked.connect(self.new_page)
        page_actions.addWidget(add_page)
        self.delete_page_button = QPushButton("Delete")
        self.delete_page_button.setObjectName("dangerAction")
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
            ("Code", "Code text", self.insert_code),
            ("Link", "Add link", self.insert_link),
        ):
            button = QPushButton(label)
            button.setToolTip(shortcut)
            button.clicked.connect(action)
            toolbar.addWidget(button)
        editor_layout.addLayout(toolbar)

        block_toolbar = QHBoxLayout()
        for label, shortcut, action in (
            ("• List", "Bulleted list", self.insert_bullets),
            ("1. List", "Numbered list", self.insert_numbered),
            ("☐ Task", "Checklist item", self.insert_task),
            ("Callout", "Callout block", self.insert_callout),
            ("Table", "Insert table", self.insert_table),
            ("—", "Divider", self.insert_divider),
        ):
            button = QPushButton(label)
            button.setToolTip(shortcut)
            button.clicked.connect(action)
            block_toolbar.addWidget(button)
        block_toolbar.addStretch(1)
        editor_layout.addLayout(block_toolbar)
        self.editor = NotesEditor()
        self.editor.setPlaceholderText("Write, plan, collect ideas, or make a checklist…")
        self.editor.textChanged.connect(self.queue_save)
        editor_layout.addWidget(self.editor, 1)
        self.save_status = QLabel("Saved locally · ready to sync with Tot")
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
        # Explicit surfaces keep the notes page consistent on Windows and KDE themes.
        self.setStyleSheet(self.styleSheet() + """
            QDialog { background:#0b0c0f; color:#e2e3e6; }
            QWidget#notesSidebar { background:#101216; border-right:1px solid #2a2d33; }
            QLabel { background:transparent; }
            QListWidget { background:#101216; border:0; outline:0; }
            QListWidget::item { padding:8px 9px; border-radius:5px; border-bottom:1px solid #1d2025; }
            QListWidget::item:selected { background:#282319; color:#f0d18a; }
            QTextEdit { border:1px solid #292d34; background:#0d0f12; padding:16px; font-size:14px; }
            QLineEdit, QComboBox { background:#111318; color:#e2e3e6; border:1px solid #30343b; padding:7px 9px; }
            QPushButton { background:#191b20; color:#d9dbe0; border:1px solid #343840; padding:5px 10px; min-height:25px; }
            QPushButton:hover { background:#24221c; border-color:#9b762e; color:#f0d18a; }
            QPushButton#primaryAction { background:#8a6522; color:#fff2d2; border:1px solid #bd913b; font-weight:700; }
            QPushButton#primaryAction:hover { background:#a57b29; }
            QPushButton#dangerAction { color:#d78378; }
            QSplitter::handle { background:#292d34; }
        """)

        # Useful actions remain reachable without taking space away from the editor.
        for key, callback in (
            ("Ctrl+Shift+N", self.new_page),
            ("Ctrl+F", self.search.setFocus),
            ("Ctrl+S", self.save_page),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(callback)

    def _connect(self):
        return connect_notes(self.database_path)

    def _initialize_database(self):
        ensure_notes_schema(self.database_path)

    def refresh_pages(self, _text=None, select_id=None):
        self.save_page()
        query = self.search.text().strip()
        conditions = ["deleted_at IS NULL"]
        parameters = []
        if query:
            pattern = f"%{query}%"
            conditions.append("(title LIKE ? OR tags LIKE ? OR content LIKE ?)")
            parameters.extend((pattern, pattern, pattern))
        if self.view_filter.currentIndex() == 2:
            conditions.append("(content LIKE ? OR content LIKE ?)")
            parameters.extend(("%☐%", "%☑%"))
        recent_limit = " LIMIT 20" if self.view_filter.currentIndex() == 1 else ""
        with self._connect() as connection:
            # Keep filters composable so search can narrow the recent and checklist views.
            rows = connection.execute(
                "SELECT id,title FROM notes WHERE " + " AND ".join(conditions)
                + " ORDER BY updated_at DESC" + recent_limit,
                parameters,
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
                "SELECT title,tags,content,revision FROM notes WHERE id=? AND deleted_at IS NULL",
                (self.page_id,),
            ).fetchone()
        if row is None:
            return
        self._loading_page = True
        self.title.setText(row[0])
        self.tags.setText(row[1])
        self.editor.setHtml(row[2])
        self.current_revision = row[3]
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
        word_count = len(self.editor.toPlainText().split())
        self.save_status.setText(f"Unsaved changes · {word_count} words")
        self.save_timer.start()

    def save_page(self):
        if self._loading_page or self.page_id is None:
            return
        self.save_timer.stop()
        from datetime import datetime, timezone

        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        title = self.title.text().strip() or "Untitled"
        tags = self.tags.text().strip()
        content = self.editor.toHtml()
        conflict_found = False
        with self._connect() as connection:
            current_page = connection.execute(
                "SELECT title,tags,content,revision FROM notes WHERE id=? AND deleted_at IS NULL",
                (self.page_id,),
            ).fetchone()
            if current_page is None:
                return
            remote_values = (current_page["title"], current_page["tags"], current_page["content"])
            local_values = (title, tags, content)
            if remote_values == local_values:
                # A phone sync may have advanced the revision without changing these fields.
                self.current_revision = current_page["revision"]
            elif current_page["revision"] != self.current_revision:
                # Preserve a phone's newer version and keep this desktop draft as a separate page.
                connection.execute(
                    "INSERT INTO notes(title,tags,content,created_at,updated_at,sync_id,revision) VALUES(?,?,?,?,?,?,1)",
                    (
                        f"{title} · desktop conflict copy",
                        tags,
                        content,
                        stamp,
                        stamp,
                        uuid.uuid4().hex,
                    ),
                )
                conflict_found = True
                self._loading_page = True
                self.title.setText(current_page["title"])
                self.tags.setText(current_page["tags"])
                self.editor.setHtml(current_page["content"])
                self._loading_page = False
                self.current_revision = current_page["revision"]
            else:
                connection.execute(
                    "UPDATE notes SET title=?,tags=?,content=?,revision=revision+1,updated_at=? WHERE id=?",
                    (title, tags, content, stamp, self.page_id),
                )
                self.current_revision += 1
        word_count = len(self.editor.toPlainText().split())
        self.save_status.setText(
            "Tot changed this page; Bee kept your draft as a conflict copy."
            if conflict_found else f"Saved locally · {word_count} words · ready to sync with Tot"
        )
        current = self.pages.currentItem()
        if current and current.data(Qt.ItemDataRole.UserRole) == self.page_id:
            current.setText(self.title.text().strip() or "Untitled")
        if conflict_found:
            self.refresh_pages(select_id=self.page_id)

    def new_page(self):
        self.save_page()
        # A new blank page should remain visible even from a filtered checklist view.
        self.view_filter.setCurrentIndex(0)
        from datetime import datetime, timezone

        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO notes(title,created_at,updated_at,sync_id,revision) VALUES(?,?,?,?,1)",
                ("Untitled", stamp, stamp, uuid.uuid4().hex),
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
        from datetime import datetime, timezone

        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as connection:
            # Keep a tombstone so Tot can remove this page on its next sync.
            connection.execute(
                "UPDATE notes SET deleted_at=?,updated_at=?,revision=revision+1 WHERE id=?",
                (stamp, stamp, self.page_id),
            )
        self.page_id = None
        self.current_revision = 0
        self.refresh_pages()

    def showEvent(self, event):
        # Pull in pages that Tot may have synchronized while Bee was closed.
        self.refresh_pages()
        super().showEvent(event)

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

    def insert_callout(self):
        # Use standard HTML so the callout stays readable in desktop rich text and Tot.
        self.editor.textCursor().insertHtml(
            "<blockquote style='margin:6px 0;padding:8px 12px;"
            "border-left:3px solid #d5aa55;background:#191713;'>Callout</blockquote><p></p>"
        )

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
