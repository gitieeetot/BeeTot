"""Bee's review-first code editor and local agent status workspace."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QProcess, QRegularExpression, QTimer, Signal, QThread, QRect, QSize
from PySide6.QtGui import QColor, QFont, QPainter, QKeySequence, QShortcut, QTextCharFormat, QTextCursor, QSyntaxHighlighter
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QSplitter,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .project_workspace import (
    ProjectFileConflictError,
    list_project_entries,
    preview_project_file,
    read_project_file,
    save_project_file,
)
from .shared import QSettings


class BeeSyntaxHighlighter(QSyntaxHighlighter):
    """Lightweight syntax colors keep the editor responsive on modest laptops."""

    def __init__(self, document):
        super().__init__(document)
        palette = {
            "keyword": "#d5aa55",
            "string": "#9fca8b",
            "comment": "#77766f",
            "number": "#d4a7d9",
            "function": "#86b7d7",
        }
        self.rules = []
        for pattern, color, bold in (
            (r"\b(class|def|return|if|elif|else|for|while|try|except|finally|with|import|from|as|async|await|pass|raise|lambda|yield|in|is|not|and|or|True|False|None|self|const|let|var|function|export|default|public|private|fun|val|var|when|object|return)\b", palette["keyword"], True),
            (r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`[^`]*`", palette["string"], False),
            (r"#.*$|//.*$", palette["comment"], False),
            (r"\b\d+(?:\.\d+)?\b", palette["number"], False),
            (r"\b[A-Za-z_][A-Za-z0-9_]*(?=\s*\()", palette["function"], False),
        ):
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            if bold:
                fmt.setFontWeight(QFont.Weight.Bold)
            self.rules.append((QRegularExpression(pattern), fmt))

    def highlightBlock(self, text):
        for expression, char_format in self.rules:
            matches = expression.globalMatch(text)
            while matches.hasNext():
                match = matches.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), char_format)


class LineNumberArea(QWidget):
    """Small editor gutter that paints line numbers without a heavy editor package."""

    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_number_area_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_line_numbers(event)


class CodeEditor(QPlainTextEdit):
    """Low-overhead code editor with a VS Code-style line-number gutter."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.line_number_area = LineNumberArea(self)
        self.blockCountChanged.connect(self.update_line_number_area_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.update_line_number_area_width()

    def line_number_area_width(self):
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def update_line_number_area_width(self, _count=0):
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def update_line_number_area(self, rect, dy):
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            self.line_number_area.update(0, rect.y(), self.line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_line_number_area_width()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.line_number_area.setGeometry(QRect(0, 0, self.line_number_area_width(), self.height()))

    def paint_line_numbers(self, event):
        painter = QPainter(self.line_number_area)
        painter.fillRect(event.rect(), QColor("#101216"))
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.setPen(QColor("#676d78"))
                painter.drawText(
                    0, top, self.line_number_area.width() - 7,
                    self.fontMetrics().height(), Qt.AlignmentFlag.AlignRight,
                    str(number + 1),
                )
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            number += 1


class AgentCommandWorker(QThread):
    """Wait for OpenCode's local plugin without blocking Bee's Qt interface."""

    completed = Signal(str, bool)

    def __init__(self, monitor, command, parent=None):
        super().__init__(parent)
        self.monitor = monitor
        self.command = command

    def run(self):
        try:
            result = self.monitor.request_command(self.command, timeout=25)
            message = result.get("accepted") and "OpenCode accepted the request." or "OpenCode completed the request."
            self.completed.emit(message, True)
        except (TimeoutError, ValueError, OSError) as error:
            self.completed.emit(str(error), False)


class BeeCodeWorkspace(QDialog):
    """Local code workbench: safe file edits, explicit builds, and live OpenCode."""

    def __init__(self, robot, parent=None):
        super().__init__(parent, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.robot = robot
        self.monitor = robot.agent_monitor
        self.settings = QSettings("Ki", "KiDesktopAssistant")
        self.project_root: Path | None = None
        self.current_file: dict[str, str] | None = None
        self.open_documents: dict[str, dict] = {}
        self._current_directory = ""
        self.process: QProcess | None = None
        self.command_workers: list[AgentCommandWorker] = []
        self.setWindowTitle("Bee Code + Agents")
        self.resize(1280, 820)
        self.setMinimumSize(780, 540)
        self._build_ui()
        self._load_initial_workspace()
        self.refresh_agents()
        # Poll gently; the OpenCode monitor already holds the events in memory.
        self.agent_timer = QTimer(self)
        self.agent_timer.setInterval(1_000)
        self.agent_timer.timeout.connect(self.refresh_agents)
        self.agent_timer.start()
        # Keep Qt's native tab and splitter surfaces on the same VS Code-like dark canvas.
        self.setStyleSheet("""
            QDialog, QWidget { background:#0b0c0f; color:#d6d7dc; font-size:10pt; }
            QLabel { background:transparent; }
            QTabWidget::pane { background:#0e1014; border:1px solid #282b31; top:-1px; }
            QTabBar { background:#0b0c0f; }
            QTabBar::tab { background:#14161a; color:#8d929d; border:1px solid #282b31; padding:8px 14px; margin-right:1px; }
            QTabBar::tab:selected { background:#0e1014; color:#e9c36d; border-top:2px solid #c99a36; }
            QTabBar::tab:hover:!selected { background:#1b1e23; color:#d6d7dc; }
            QTreeWidget, QListWidget, QPlainTextEdit, QTextEdit, QLineEdit, QComboBox {
                background:#0d0f12; color:#d6d7dc; border:1px solid #292d34; selection-background-color:#493819; selection-color:#f4e6c3;
            }
            QTreeWidget, QListWidget { outline:0; }
            QTreeWidget::item, QListWidget::item { padding:5px 6px; border-bottom:1px solid #181a1e; }
            QTreeWidget::item:selected, QListWidget::item:selected { background:#282216; color:#f0d18a; }
            QPlainTextEdit { padding:8px; font-size:10pt; }
            QPushButton { background:#17191d; color:#d9dbe0; border:1px solid #343840; padding:6px 11px; min-height:27px; }
            QPushButton:hover { background:#24221c; border-color:#9b762e; color:#f0d18a; }
            QPushButton#primaryAction { background:#77591f; color:#f4e8c9; border:1px solid #a37b2c; font-weight:700; }
            QPushButton#primaryAction:hover { background:#92702a; }
            QPushButton:pressed { background:#101114; }
            QPushButton:disabled { background:#111216; color:#646873; border-color:#22252b; }
            QSplitter::handle { background:#25282e; }
            QSplitter::handle:horizontal { width:3px; }
            QSplitter::handle:vertical { height:3px; }
            QToolButton { background:transparent; color:#8b909a; border:0; padding:7px 3px; font-size:9pt; }
            QToolButton:hover { color:#f0d18a; background:#1c1e23; }
            QToolButton:checked { color:#f0d18a; border-left:2px solid #c99a36; }
            QScrollBar:vertical { background:#0b0c0f; width:9px; margin:0; }
            QScrollBar::handle:vertical { background:#353941; min-height:24px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
        """)
        # Choose concrete installed fonts explicitly; distro and Windows fonts differ.
        ui_font = QFont("Segoe UI", 9)
        for widget in (self, *self.findChildren(QWidget)):
            widget.setFont(ui_font)
        code_font = QFont("Consolas", 10)
        for widget in (self.editor, self.problems, self.output, self.debug_output, self.terminal):
            widget.setFont(code_font)
        self.editor_minimap.setFont(QFont("Consolas", 3))
        self.editor.update_line_number_area_width()
        self.minimap_timer = QTimer(self)
        self.minimap_timer.setSingleShot(True)
        self.minimap_timer.setInterval(180)
        self.minimap_timer.timeout.connect(self.refresh_minimap)
        # Familiar editor shortcuts still route saves through Bee's review screen.
        for key, callback in (
            ("Ctrl+P", self.focus_file_filter),
            ("Ctrl+F", self.focus_file_filter),
            ("Ctrl+S", self.review_save_file),
            ("Ctrl+Shift+B", self.run_build_task),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(callback)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(14, 9, 12, 9)
        top.setSpacing(10)
        self.workspace_label = QLabel("Choose a project folder to open code")
        self.workspace_label.setStyleSheet("color:#e3bd64; font-weight:700; background:transparent;")
        top.addWidget(self.workspace_label, 1)
        choose = QPushButton("Open folder…")
        choose.clicked.connect(self.choose_workspace)
        top.addWidget(choose)
        root.addLayout(top)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self._build_code_tab()
        self._build_agent_tab()
        status = QWidget()
        status.setFixedHeight(24)
        status.setStyleSheet("background:#17191d; border-top:1px solid #30343b;")
        status_layout = QHBoxLayout(status)
        status_layout.setContentsMargins(10, 0, 10, 0)
        self.status_message = QLabel("Bee Code  ·  ready")
        self.status_position = QLabel("Ln 1, Col 1")
        self.status_language = QLabel("Plain Text")
        self.status_encoding = QLabel("UTF-8")
        for label in (self.status_message, self.status_position, self.status_language, self.status_encoding):
            label.setStyleSheet("color:#aeb3bd; font-size:8pt; background:transparent;")
        status_layout.addWidget(self.status_message, 1)
        status_layout.addWidget(self.status_position)
        status_layout.addSpacing(14)
        status_layout.addWidget(self.status_language)
        status_layout.addSpacing(14)
        status_layout.addWidget(self.status_encoding)
        root.addWidget(status)

    def _build_code_tab(self):
        """Arrange the workspace like VS Code: explorer, editor, and bottom panel."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.code_page = page

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(12, 8, 12, 8)
        toolbar.setSpacing(8)
        self.workspace_name = QLabel("NO FOLDER OPEN")
        self.workspace_name.setStyleSheet("color:#858b96; font-size:9pt; font-weight:700; background:transparent;")
        toolbar.addWidget(self.workspace_name)
        toolbar.addSpacing(12)
        self.path_label = QLabel("No file open")
        self.path_label.setStyleSheet("color:#9ca2ad; background:transparent;")
        toolbar.addWidget(self.path_label, 1)
        self.task_picker = QComboBox()
        self.task_picker.addItems((
            "Python · syntax check",
            "Python · unit tests",
            "Android · debug APK",
        ))
        self.task_picker.setMinimumWidth(190)
        toolbar.addWidget(self.task_picker)
        self.build_button = QPushButton("▶  Run task")
        self.build_button.setObjectName("primaryAction")
        self.build_button.clicked.connect(self.run_build_task)
        toolbar.addWidget(self.build_button)
        self.save_button = QPushButton("Review changes")
        self.save_button.clicked.connect(self.review_save_file)
        self.save_button.setEnabled(False)
        toolbar.addWidget(self.save_button)
        layout.addLayout(toolbar)

        # The upper editor and lower output area are resizable like VS Code's workbench.
        self.code_splitter = QSplitter(Qt.Orientation.Vertical)
        upper = QSplitter(Qt.Orientation.Horizontal)
        activity_bar = QWidget()
        activity_bar.setFixedWidth(48)
        activity_layout = QVBoxLayout(activity_bar)
        activity_layout.setContentsMargins(2, 8, 2, 8)
        activity_layout.setSpacing(5)
        self.activity_group = QButtonGroup(activity_bar)
        self.activity_group.setExclusive(True)
        for glyph, tooltip, action in (
            ("▤", "Explorer", self.show_explorer),
            ("⌕", "Find files in this folder", self.focus_file_filter),
            ("⑂", "Source control", self.open_source_control),
            ("▶", "Run a named task", self.open_task_picker),
            ("AG", "Open agent sessions", self.show_agents),
        ):
            button = QToolButton()
            button.setText(glyph)
            button.setToolTip(tooltip)
            button.setCheckable(True)
            button.clicked.connect(action)
            self.activity_group.addButton(button)
            activity_layout.addWidget(button)
            if glyph == "▤":
                self.explorer_activity_button = button
                button.setChecked(True)
            elif glyph == "AG":
                self.agent_activity_button = button
        activity_layout.addStretch(1)
        upper.addWidget(activity_bar)

        explorer = QWidget()
        explorer_layout = QVBoxLayout(explorer)
        explorer_layout.setContentsMargins(0, 0, 0, 0)
        explorer_layout.setSpacing(0)
        explorer_heading = QLabel("  EXPLORER")
        explorer_heading.setFixedHeight(32)
        explorer_heading.setStyleSheet("color:#8e949e; font-size:9pt; font-weight:700; border-bottom:1px solid #282b31; background:#111318;")
        explorer_layout.addWidget(explorer_heading)
        self.file_filter = QLineEdit()
        self.file_filter.setPlaceholderText("Filter this folder…")
        self.file_filter.setClearButtonEnabled(True)
        self.file_filter.textChanged.connect(lambda _text: self._refresh_file_tree(self._current_directory))
        explorer_layout.addWidget(self.file_filter)
        open_heading = QLabel("  OPEN EDITORS")
        open_heading.setFixedHeight(27)
        open_heading.setStyleSheet("color:#828894; font-size:8pt; font-weight:700; background:#111318;")
        explorer_layout.addWidget(open_heading)
        self.open_editors = QListWidget()
        self.open_editors.setMaximumHeight(118)
        self.open_editors.itemDoubleClicked.connect(self.select_open_editor_item)
        explorer_layout.addWidget(self.open_editors)
        self.folder_heading = QLabel("  NO FOLDER")
        self.folder_heading.setFixedHeight(29)
        self.folder_heading.setStyleSheet("color:#aeb3bd; font-size:8pt; font-weight:700; background:#111318; border-top:1px solid #282b31;")
        explorer_layout.addWidget(self.folder_heading)
        self.file_tree = QTreeWidget()
        self.file_tree.setHeaderHidden(True)
        self.file_tree.itemDoubleClicked.connect(self.open_tree_item)
        explorer_layout.addWidget(self.file_tree, 1)
        upper.addWidget(explorer)

        editor_area = QWidget()
        editor_layout = QVBoxLayout(editor_area)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.setSpacing(0)
        self.editor_tabs = QTabWidget()
        self.editor_tabs.setDocumentMode(True)
        self.editor_tabs.setTabsClosable(True)
        self.editor_tabs.tabCloseRequested.connect(self.close_editor_tab)
        self.editor = CodeEditor()
        self.welcome_editor = self.editor
        self.editor.setPlaceholderText("Choose a file in Explorer to start editing.")
        self.editor.setReadOnly(True)
        self.editor.textChanged.connect(self.update_editor_state)
        self.highlighter = BeeSyntaxHighlighter(self.editor.document())
        self.editor_tabs.addTab(self.editor, "Welcome")
        editor_row = QWidget()
        editor_row_layout = QHBoxLayout(editor_row)
        editor_row_layout.setContentsMargins(0, 0, 0, 0)
        editor_row_layout.setSpacing(0)
        editor_row_layout.addWidget(self.editor_tabs, 1)
        self.editor_minimap = QPlainTextEdit()
        self.editor_minimap.setReadOnly(True)
        self.editor_minimap.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.editor_minimap.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor_minimap.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.editor_minimap.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.editor_minimap.setFixedWidth(105)
        self.editor_minimap.setStyleSheet("QPlainTextEdit { color:#747b85; background:#101216; border:0; padding:3px; }")
        minimap_font = QFont("Consolas", 3)
        self.editor_minimap.setFont(minimap_font)
        editor_row_layout.addWidget(self.editor_minimap)
        self.editor_tabs.currentChanged.connect(self.on_editor_tab_changed)
        editor_layout.addWidget(editor_row, 1)
        upper.addWidget(editor_area)
        upper.setSizes((48, 255, 900))
        self.code_splitter.addWidget(upper)

        self.problems = QPlainTextEdit()
        self.problems.setReadOnly(True)
        self.problems.setPlaceholderText("Build and compiler errors will appear here.")
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("Build and task output will appear here.")
        self.debug_output = QPlainTextEdit()
        self.debug_output.setReadOnly(True)
        self.debug_output.setPlainText(
            "Bee can compile and run approved workspace tasks. Interactive debugging is not configured yet."
        )
        self.terminal = QPlainTextEdit()
        self.terminal.setReadOnly(True)
        self.terminal.setPlaceholderText("Task process output appears here; Bee does not expose an unrestricted shell in this panel.")
        self.ports = QListWidget()
        self.ports.itemDoubleClicked.connect(self.open_detected_port)
        self.bottom_tabs = QTabWidget()
        self.bottom_tabs.setDocumentMode(True)
        self.bottom_tabs.addTab(self.problems, "Problems")
        self.bottom_tabs.addTab(self.output, "Output")
        self.bottom_tabs.addTab(self.debug_output, "Debug Console")
        self.bottom_tabs.addTab(self.terminal, "Terminal")
        self.bottom_tabs.addTab(self.ports, "Ports")
        self.code_splitter.addWidget(self.bottom_tabs)
        self.code_splitter.setSizes((560, 210))
        layout.addWidget(self.code_splitter, 1)
        self.tabs.addTab(page, "Code")

    def _build_agent_tab(self):
        page = QWidget()
        self.agent_page = page
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        self.agent_summary = QLabel("Waiting for the OpenCode monitor…")
        self.agent_summary.setStyleSheet("color:#d5aa55; font-weight:700;")
        layout.addWidget(self.agent_summary)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.sessions = QListWidget()
        self.sessions.currentItemChanged.connect(self.refresh_agent_details)
        split.addWidget(self.sessions)
        details = QWidget()
        detail_layout = QVBoxLayout(details)
        detail_layout.setContentsMargins(6, 0, 0, 0)
        self.session_heading = QLabel("Select an OpenCode session")
        self.session_heading.setStyleSheet("font-weight:700; color:#e9e5dc;")
        detail_layout.addWidget(self.session_heading)
        self.permission_list = QListWidget()
        self.permission_list.setMaximumHeight(125)
        detail_layout.addWidget(self.permission_list)
        self.event_feed = QPlainTextEdit()
        self.event_feed.setReadOnly(True)
        self.event_feed.setPlaceholderText("Recent tools and status events will appear here.")
        detail_layout.addWidget(self.event_feed, 1)
        prompt_row = QHBoxLayout()
        self.agent_prompt = QLineEdit()
        self.agent_prompt.setPlaceholderText("Send an instruction to the selected session…")
        prompt_row.addWidget(self.agent_prompt, 1)
        send = QPushButton("Send")
        send.clicked.connect(self.send_agent_prompt)
        prompt_row.addWidget(send)
        detail_layout.addLayout(prompt_row)
        split.addWidget(details)
        split.setSizes((260, 760))
        layout.addWidget(split, 1)
        self.tabs.addTab(page, "Agents")

    def _load_initial_workspace(self):
        saved = self.settings.value("code/workspace", "", type=str)
        candidates = (saved, str(self.robot.chat.project_root or ""), str(Path.home() / "Projects"))
        for candidate in candidates:
            folder = Path(candidate).expanduser() if candidate else None
            if folder and folder.is_dir() and not folder.is_symlink():
                self.set_workspace(folder)
                return

    def choose_workspace(self):
        start = str(self.project_root or Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Choose code workspace", start)
        if folder:
            self.set_workspace(Path(folder))

    def set_workspace(self, folder: Path):
        # Root symlinks are refused so all editor paths stay inside the folder chosen by the user.
        if folder.is_symlink() or not folder.is_dir():
            QMessageBox.warning(self, "Invalid workspace", "Choose a real, existing project folder.")
            return False
        folder = folder.resolve()
        if self.project_root == folder:
            return True
        if any(document["dirty"] for document in self.open_documents.values()):
            answer = QMessageBox.question(
                self,
                "Switch workspace?",
                "Some editor tabs have unreviewed changes. Close them without saving and switch folders?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        # A workspace owns its relative file paths, so discard old tabs before changing roots.
        for document in self.open_documents.values():
            document["editor"].deleteLater()
        self.open_documents.clear()
        self.open_editors.clear()
        while self.editor_tabs.count():
            self.editor_tabs.removeTab(0)
        self.editor_tabs.addTab(self.welcome_editor, "Welcome")
        self.editor_tabs.setCurrentWidget(self.welcome_editor)
        self.welcome_editor.clear()
        self.current_file = None
        self.editor = self.welcome_editor
        self.project_root = folder
        self.settings.setValue("code/workspace", str(self.project_root))
        self.workspace_label.setText(str(self.project_root))
        self.workspace_name.setText(self.project_root.name.upper())
        self.folder_heading.setText(f"  ▾  {self.project_root.name.upper()}")
        self.path_label.setText("No file open")
        self.file_filter.clear()
        self._current_directory = ""
        self.editor_minimap.clear()
        self._refresh_file_tree("")
        self.save_button.setEnabled(False)
        self.update_status_bar()
        return True

    def _refresh_file_tree(self, relative_path: str):
        self.file_tree.clear()
        if self.project_root is None:
            return
        self._current_directory = relative_path
        try:
            listing = list_project_entries(relative_path, project_root=self.project_root)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Workspace unavailable", str(error))
            return
        if relative_path:
            parent_path = relative_path.rpartition("/")[0]
            parent = QTreeWidgetItem(("↑  ..",))
            parent.setData(0, Qt.ItemDataRole.UserRole, ("directory", parent_path))
            self.file_tree.addTopLevelItem(parent)
        for entry in listing["entries"]:
            path = entry["path"]
            if self.file_filter.text().strip().casefold() not in entry["name"].casefold():
                continue
            label = ("▸  " if entry["type"] == "directory" else "   ") + entry["name"]
            item = QTreeWidgetItem((label,))
            item.setData(0, Qt.ItemDataRole.UserRole, (entry["type"], path))
            item.setToolTip(0, path)
            self.file_tree.addTopLevelItem(item)

    def open_tree_item(self, item, _column=0):
        entry_type, relative_path = item.data(0, Qt.ItemDataRole.UserRole)
        if entry_type == "directory":
            self._refresh_file_tree(relative_path)
            return
        if self.project_root is None:
            return
        if relative_path in self.open_documents:
            self.editor_tabs.setCurrentWidget(self.open_documents[relative_path]["editor"])
            self.tabs.setCurrentWidget(self.code_page)
            return
        try:
            file_data = read_project_file(relative_path, project_root=self.project_root)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "File unavailable", str(error))
            return
        editor = CodeEditor()
        editor.setFont(QFont("Consolas", 10))
        editor.setPlainText(file_data["content"])
        editor.update_line_number_area_width()
        highlighter = BeeSyntaxHighlighter(editor.document())
        self.open_documents[relative_path] = {
            "file": file_data,
            "editor": editor,
            "highlighter": highlighter,
            "dirty": False,
        }
        editor.textChanged.connect(lambda path=relative_path: self.update_editor_state(path))
        editor.cursorPositionChanged.connect(self.update_status_bar)
        if self.editor_tabs.indexOf(self.welcome_editor) >= 0:
            self.editor_tabs.removeTab(self.editor_tabs.indexOf(self.welcome_editor))
        tab_index = self.editor_tabs.addTab(editor, Path(relative_path).name)
        self.editor_tabs.setTabToolTip(tab_index, relative_path)
        list_item = QListWidgetItem(relative_path)
        list_item.setData(Qt.ItemDataRole.UserRole, relative_path)
        list_item.setToolTip(relative_path)
        self.open_editors.addItem(list_item)
        self.editor_tabs.setCurrentIndex(tab_index)
        self.tabs.setCurrentWidget(self.code_page)
        self.update_editor_state(relative_path)
        self.editor.setFocus()

    def select_open_editor_item(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        document = self.open_documents.get(path)
        if document:
            self.editor_tabs.setCurrentWidget(document["editor"])

    def on_editor_tab_changed(self, index):
        widget = self.editor_tabs.widget(index) if index >= 0 else self.welcome_editor
        if widget is None:
            return
        self.editor = widget
        self.current_file = None
        self.highlighter = None
        for path, document in self.open_documents.items():
            if document["editor"] is widget:
                self.current_file = document["file"]
                self.highlighter = document["highlighter"]
                self.path_label.setText(path)
                self.editor_minimap.setPlainText(widget.toPlainText())
                for row in range(self.open_editors.count()):
                    item = self.open_editors.item(row)
                    if item.data(Qt.ItemDataRole.UserRole) == path:
                        self.open_editors.setCurrentItem(item)
                        break
                break
        else:
            self.path_label.setText("No file open")
            self.editor_minimap.clear()
        is_dirty = bool(self.current_file and self.open_documents[self.current_file["path"]]["dirty"])
        self.save_button.setEnabled(is_dirty)
        self.status_message.setText(
            "● Modified · review changes before saving" if is_dirty else "Bee Code  ·  ready"
        )
        self.update_status_bar()

    def refresh_minimap(self):
        """Debounce the tiny overview so typing stays light on lower-power laptops."""
        self.editor_minimap.setPlainText(self.editor.toPlainText())

    def update_editor_state(self, path=None):
        path = path or (self.current_file["path"] if self.current_file else None)
        if path not in self.open_documents:
            self.save_button.setEnabled(False)
            return
        document = self.open_documents[path]
        document["dirty"] = document["editor"].toPlainText() != document["file"]["content"]
        basename = Path(path).name
        index = self.editor_tabs.indexOf(document["editor"])
        self.editor_tabs.setTabText(index, basename + ("  ●" if document["dirty"] else ""))
        for row in range(self.open_editors.count()):
            item = self.open_editors.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == path:
                item.setText(path + ("  ●" if document["dirty"] else ""))
                break
        if document["editor"] is self.editor:
            self.current_file = document["file"]
            self.save_button.setEnabled(document["dirty"])
            self.minimap_timer.start()
            self.status_message.setText(
                "● Modified · review changes before saving" if document["dirty"] else "Bee Code  ·  ready"
            )
            self.update_status_bar()

    def close_editor_tab(self, index):
        editor = self.editor_tabs.widget(index)
        path = next((key for key, item in self.open_documents.items() if item["editor"] is editor), None)
        if path is None:
            if editor is self.welcome_editor:
                self.editor_tabs.removeTab(index)
            return
        document = self.open_documents[path]
        if document["dirty"]:
            answer = QMessageBox.question(
                self,
                "Discard unreviewed changes?",
                f"Close {Path(path).name} and discard its unreviewed edits?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.editor_tabs.removeTab(index)
        editor.deleteLater()
        del self.open_documents[path]
        for row in range(self.open_editors.count() - 1, -1, -1):
            if self.open_editors.item(row).data(Qt.ItemDataRole.UserRole) == path:
                self.open_editors.takeItem(row)
        if self.editor_tabs.count() == 0:
            self.editor_tabs.addTab(self.welcome_editor, "Welcome")
        self.update_status_bar()

    def update_status_bar(self):
        cursor = self.editor.textCursor()
        self.status_position.setText(f"Ln {cursor.blockNumber() + 1}, Col {cursor.positionInBlock() + 1}")
        suffix = Path(self.current_file["path"]).suffix.lower() if self.current_file else ""
        language = {
            ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript", ".kt": "Kotlin",
            ".html": "HTML", ".css": "CSS", ".json": "JSON", ".md": "Markdown", ".sh": "Shell",
        }.get(suffix, "Plain Text")
        self.status_language.setText(language)

    def show_explorer(self):
        self.tabs.setCurrentWidget(self.code_page)
        self.explorer_activity_button.setChecked(True)

    def focus_file_filter(self):
        self.show_explorer()
        self.file_filter.setFocus()

    def open_source_control(self):
        self.show_explorer()
        self.robot.show_git_report("status")

    def open_task_picker(self):
        self.show_explorer()
        self.task_picker.setFocus()
        self.task_picker.showPopup()

    def show_agents(self):
        self.tabs.setCurrentWidget(self.agent_page)
        self.agent_activity_button.setChecked(True)

    def review_save_file(self):
        if self.project_root is None or self.current_file is None:
            return
        content = self.editor.toPlainText()
        try:
            review = preview_project_file(
                self.current_file["path"], content, self.current_file["sha256"], self.project_root
            )
        except (ProjectFileConflictError, OSError, ValueError) as error:
            QMessageBox.warning(self, "Could not review changes", str(error))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Review code changes")
        dialog.resize(820, 620)
        layout = QVBoxLayout(dialog)
        # The displayed unified diff is the same exact content whose hash is checked at save time.
        diff_view = QPlainTextEdit()
        diff_view.setReadOnly(True)
        diff_view.setPlainText(review["diff"])
        layout.addWidget(QLabel(f"Review {review['path']} before Bee writes it."))
        layout.addWidget(diff_view, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(dialog.reject)
        buttons.addWidget(cancel)
        save = QPushButton("Save reviewed file")
        save.clicked.connect(dialog.accept)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            saved = save_project_file(
                self.current_file["path"], content, self.current_file["sha256"], self.project_root
            )
        except (ProjectFileConflictError, OSError, ValueError) as error:
            QMessageBox.warning(self, "Could not save file", str(error))
            return
        self.current_file = {**self.current_file, "content": content, "sha256": saved["sha256"]}
        document = self.open_documents.get(self.current_file["path"])
        if document is not None:
            document["file"] = self.current_file
            document["dirty"] = False
        self.save_button.setEnabled(False)
        self.update_editor_state(self.current_file["path"])
        self.status_message.setText(f"Saved {saved['path']} after reviewing changes")
        self.statusBarMessage(f"Saved {saved['path']} after reviewing the diff.")

    def _task_spec(self):
        label = self.task_picker.currentText()
        if label.startswith("Python · syntax"):
            excluded = r"(^|[/\\])(\.git|\.venv|venv|build|dist)([/\\]|$)"
            return sys.executable, ["-m", "compileall", "-q", "-x", excluded, "."], "Python syntax check"
        if label.startswith("Python · unit"):
            return sys.executable, ["-m", "unittest", "discover", "-s", "tests"], "Python unit tests"
        wrapper = "android/gradlew.bat" if sys.platform == "win32" else "android/gradlew"
        args = ["--no-daemon", "-p", "android", ":app:assembleDebug"]
        if sys.platform == "win32":
            # Windows batch files need cmd.exe as their process host under QProcess.
            program = os.environ.get("COMSPEC", "cmd.exe")
            wrapper_path = str(self.project_root / wrapper) if self.project_root else wrapper
            args = ["/d", "/s", "/c", f'"{wrapper_path}" ' + " ".join(args)]
        else:
            # Calling the Gradle wrapper through sh also works when its executable bit is unset.
            program = "sh"
            args.insert(0, wrapper)
        return program, args, "Android debug APK build"

    def run_build_task(self):
        if self.project_root is None:
            self.choose_workspace()
            if self.project_root is None:
                return
        if self.process is not None and self.process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Build already running", "Wait for the current task to finish or cancel it first.")
            return
        program, arguments, label = self._task_spec()
        command = " ".join((program, *arguments))
        answer = QMessageBox.question(
            self,
            "Run project task?",
            f"Bee will run this named task in:\n{self.project_root}\n\n{command}\n\nProject build files can execute code. Continue only for a workspace you trust.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.output.clear()
        self.problems.clear()
        self.terminal.clear()
        self.ports.clear()
        self.output.appendPlainText(f"{label}\n{self.project_root}\n$ {command}\n")
        self.terminal.setPlainText(f"[Bee task] {command}\n")
        self.status_message.setText(f"Running {label}…")
        process = QProcess(self)
        self.process = process
        process.setWorkingDirectory(str(self.project_root))
        process.setProgram(program)
        process.setArguments(arguments)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(lambda: self._read_task_output(process))
        process.finished.connect(self._task_finished)
        process.errorOccurred.connect(lambda error: self._task_process_error(process, error))
        self.build_button.setText("Running…")
        self.build_button.setEnabled(False)
        process.start()
        self.tabs.setCurrentWidget(self.code_page)
        self.bottom_tabs.setCurrentWidget(self.output)

    def _read_task_output(self, process):
        text = bytes(process.readAllStandardOutput()).decode(errors="replace")
        if not text:
            return
        self.output.moveCursor(QTextCursor.MoveOperation.End)
        self.output.insertPlainText(text)
        self.terminal.moveCursor(QTextCursor.MoveOperation.End)
        self.terminal.insertPlainText(text)
        self._collect_problems(text)
        self._collect_ports(text)

    def _collect_problems(self, text):
        # Keep compiler diagnostics human-readable without requiring language-specific packages.
        for line in text.splitlines():
            if re.search(r"(?i)(\berror\b|\bfailed\b|syntaxerror|traceback)", line):
                self.problems.appendPlainText(line)

    def _collect_ports(self, text):
        for host, port in re.findall(r"\b(localhost|127\.0\.0\.1):(\d{2,5})\b", text):
            url = f"http://{host}:{port}"
            if not any(self.ports.item(index).text() == url for index in range(self.ports.count())):
                self.ports.addItem(url)

    def open_detected_port(self, item):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl(item.text()))

    def _task_finished(self, exit_code, exit_status):
        self.build_button.setText("▶  Run task")
        self.build_button.setEnabled(True)
        result = "succeeded" if exit_code == 0 and exit_status == QProcess.ExitStatus.NormalExit else "failed"
        self.terminal.appendPlainText(f"\n[Bee task {result} · exit {exit_code}]")
        self.output.appendPlainText(f"\n[Bee task {result} · exit {exit_code}]")
        self.status_message.setText(f"Task {result} · exit {exit_code}")
        self.process = None

    def _task_process_error(self, process, error):
        self._read_task_output(process)
        if error == QProcess.ProcessError.FailedToStart:
            # A missing interpreter or Gradle wrapper should release the UI immediately.
            self.terminal.appendPlainText("\n[Bee could not start this task. Check its prerequisites and workspace path.]")
            self.output.appendPlainText("\n[Bee could not start this task. Check its prerequisites and workspace path.]")
            self.status_message.setText("Task could not start · check its prerequisites")
            self.build_button.setText("▶  Run task")
            self.build_button.setEnabled(True)
            self.process = None

    def refresh_agents(self):
        if not self.monitor.enabled:
            self.agent_summary.setText("OpenCode monitor is off. Enable it in Bee's phone/agent settings.")
            self.sessions.clear()
            self.permission_list.clear()
            self.event_feed.clear()
            return
        snapshot = self.monitor.agent_snapshot()
        selected_id = self.sessions.currentItem().data(Qt.ItemDataRole.UserRole) if self.sessions.currentItem() else ""
        self.sessions.blockSignals(True)
        self.sessions.clear()
        active_sessions = snapshot.get("sessions", [])
        for session in active_sessions:
            title = session.get("title") or "OpenCode session"
            project = session.get("project") or "project"
            status = str(session.get("status", "unknown")).upper()
            item = QListWidgetItem(f"●  {project}  ·  {status}\n   {title}")
            item.setData(Qt.ItemDataRole.UserRole, session["id"])
            self.sessions.addItem(item)
            if session["id"] == selected_id:
                self.sessions.setCurrentItem(item)
        if not self.sessions.currentItem() and self.sessions.count():
            self.sessions.setCurrentRow(0)
        self.sessions.blockSignals(False)
        permission_count = len(snapshot.get("permissions", []))
        self.agent_summary.setText(
            f"OpenCode · {len(active_sessions)} session(s) · {permission_count} permission(s) need review"
        )
        self.refresh_agent_details(self.sessions.currentItem())

    def refresh_agent_details(self, current, _previous=None):
        session_id = current.data(Qt.ItemDataRole.UserRole) if current else ""
        if not session_id:
            self.session_heading.setText("No OpenCode session yet")
            self.permission_list.clear()
            self.event_feed.setPlainText("Start an OpenCode session; its activity will appear here.")
            return
        snapshot = self.monitor.agent_snapshot()
        session = next((item for item in snapshot.get("sessions", []) if item["id"] == session_id), None)
        self.session_heading.setText(
            f"{session.get('project', 'Project')}  ·  {session.get('status', 'unknown').upper()}\n{session.get('title', 'OpenCode session')}"
            if session else "OpenCode session ended"
        )
        self.permission_list.clear()
        for permission in snapshot.get("permissions", []):
            if permission.get("session_id") != session_id:
                continue
            card = QWidget()
            row = QHBoxLayout(card)
            row.setContentsMargins(4, 2, 4, 2)
            description = QLabel(f"Needs review: {permission.get('title', 'Permission')}")
            description.setWordWrap(True)
            row.addWidget(description, 1)
            allow = QPushButton("Allow once")
            allow.clicked.connect(lambda _checked=False, p=permission, sid=session_id: self.answer_permission(sid, p, "once"))
            row.addWidget(allow)
            deny = QPushButton("Deny")
            deny.clicked.connect(lambda _checked=False, p=permission, sid=session_id: self.answer_permission(sid, p, "reject"))
            row.addWidget(deny)
            item = QListWidgetItem()
            item.setSizeHint(card.sizeHint())
            self.permission_list.addItem(item)
            self.permission_list.setItemWidget(item, card)
        events = [event for event in snapshot.get("events", []) if event.get("session_id") == session_id]
        self.event_feed.setPlainText("\n".join(
            f"{event.get('type', 'event')}  ·  {event.get('tool', '')}  ·  {event.get('time', 0):.0f}"
            for event in events[-30:]
        ))

    def answer_permission(self, session_id, permission, response):
        decision = "Allow this request once" if response == "once" else "Deny this request"
        answer = QMessageBox.question(
            self,
            "Review OpenCode permission",
            f"{decision}?\n\n{permission.get('title', 'Permission')}\n{permission.get('patterns', [])}\n\nBee will not remember this choice.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._send_agent_command({
            "action": "permission",
            "session_id": session_id,
            "permission_id": permission["id"],
            "response": response,
        })

    def send_agent_prompt(self):
        current = self.sessions.currentItem()
        text = self.agent_prompt.text().strip()
        if not current or not text:
            return
        self.agent_prompt.clear()
        self._send_agent_command({
            "action": "prompt",
            "session_id": current.data(Qt.ItemDataRole.UserRole),
            "text": text,
        })

    def _send_agent_command(self, command):
        worker = AgentCommandWorker(self.monitor, command, self)
        self.command_workers.append(worker)
        worker.completed.connect(self._agent_command_finished)
        worker.finished.connect(lambda w=worker: self.command_workers.remove(w) if w in self.command_workers else None)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _agent_command_finished(self, message, succeeded):
        self.agent_summary.setText(message if succeeded else f"OpenCode: {message}")
        self.refresh_agents()

    def statusBarMessage(self, message):
        self.status_message.setText(message)

    def closeEvent(self, event):
        if self.process is not None and self.process.state() != QProcess.ProcessState.NotRunning:
            answer = QMessageBox.question(
                self,
                "Stop build?",
                "A project task is still running. Stop it before closing the code workspace?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.process.terminate()
            if not self.process.waitForFinished(1_500):
                self.process.kill()
        super().closeEvent(event)
