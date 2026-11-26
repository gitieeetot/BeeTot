"""The compact Bee control panel and navigation."""

from __future__ import annotations

from .shared import *
from .dashboard import DraggableHeader

class CompanionWindow(QDialog):
    """Single topbar window that hosts Bee chat and desktop controls."""

    def __init__(self, chat, dashboard, parent=None):
        super().__init__(parent)
        self.chat = chat
        self.dashboard = dashboard
        self.setWindowTitle("Bee&Tot")
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(420, 460)
        self.resize(760, 700)
        self.setStyleSheet("""
            QDialog#companionWindow { background:#21190f; color:#ffe2a0; border:2px solid #8a632c; border-radius:12px; }
            QFrame#companionTopbar { background:#352716; border:2px solid #65491f; border-radius:10px; }
            QLabel#brandMark { background:#e6ab49; color:#21190f; font-size:11px; font-weight:800; border-radius:8px; min-width:27px; max-width:27px; min-height:27px; max-height:27px; qproperty-alignment: AlignCenter; }
            QLabel#brandTitle { color:#fff1bd; font-size:14px; font-weight:700; }
            QLabel#brandStatus { color:#c8b78e; font-size:9px; letter-spacing:0.5px; }
            QPushButton#topbarAction { min-width:34px; max-width:34px; min-height:34px; max-height:34px; padding:0; border-radius:8px; background:#4a351c; color:#ffe2a0; border:2px solid #84612a; }
            QPushButton#topbarAction:hover { background:#65491f; }
            QPushButton#windowControl { min-width:32px; max-width:32px; min-height:32px; max-height:32px; padding:0; border-radius:8px; background:#3b2b16; color:#ffe2a0; border:2px solid #65491f; font-size:16px; }
            QPushButton#windowControl:hover { background:#65491f; }
            QStackedWidget#companionPages { background:#21190f; border:0; border-radius:10px; }
        """)
        self.setObjectName("companionWindow")

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        topbar = DraggableHeader()
        topbar.setObjectName("companionTopbar")
        bar = QHBoxLayout(topbar)
        bar.setContentsMargins(10, 7, 8, 7)
        bar.setSpacing(6)

        brand_mark = QLabel("K")
        brand_mark.setObjectName("brandMark")
        bar.addWidget(brand_mark)
        brand_col = QVBoxLayout()
        brand_col.setSpacing(1)
        brand_title = QLabel("Bee&Tot")
        brand_title.setObjectName("brandTitle")
        brand_status = QLabel("LOCAL COMPANION")
        self.brand_status = brand_status
        brand_status.setObjectName("brandStatus")
        brand_col.addWidget(brand_title)
        brand_col.addWidget(brand_status)
        bar.addLayout(brand_col)
        bar.addSpacing(8)

        bar.addStretch()
        self.audio_state_label = self.dashboard.audio_state_label
        bar.addWidget(self.audio_state_label)

        self.summary_button = QPushButton()
        self.summary_button.setObjectName("topbarAction")
        self.summary_button.setIcon(line_icon("activity"))
        self.summary_button.setIconSize(QSize(19, 19))
        self.summary_button.setToolTip("View activity log and summary")
        self.summary_button.setAccessibleName("Activity log and summary")
        self.summary_button.clicked.connect(self.dashboard.open_ki_summary)
        bar.addWidget(self.summary_button)
        self.add_app_button = QPushButton()
        self.add_app_button.setObjectName("topbarAction")
        self.add_app_button.setIcon(line_icon("add_app"))
        self.add_app_button.setIconSize(QSize(19, 19))
        self.add_app_button.setToolTip("Add an app shortcut to the control panel")
        self.add_app_button.setAccessibleName("Add app")
        self.add_app_button.clicked.connect(self.dashboard.add_app)
        bar.addWidget(self.add_app_button)
        minimize_button = QPushButton()
        minimize_button.setIcon(line_icon("minimize"))
        minimize_button.setIconSize(QSize(18, 18))
        minimize_button.setAccessibleName("Minimize Bee's panel")
        minimize_button.setObjectName("windowControl")
        minimize_button.setToolTip("Minimize Bee's panel")
        minimize_button.clicked.connect(self.showMinimized)
        bar.addWidget(minimize_button)
        close_button = QPushButton()
        close_button.setIcon(line_icon("close"))
        close_button.setIconSize(QSize(17, 17))
        close_button.setAccessibleName("Hide Bee's panel")
        close_button.setObjectName("windowControl")
        close_button.setToolTip("Hide Bee's panel")
        close_button.clicked.connect(self.hide_panel)
        bar.addWidget(close_button)
        root.addWidget(topbar)

        self.pages = QStackedWidget()
        self.pages.setObjectName("companionPages")
        self.pages.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.chat.window_header.hide()
        self.chat.navigation_bar.hide()
        self.dashboard.window_header.hide()
        self.dashboard.navigation_bar.hide()
        self.dashboard.resize_grip.hide()
        for page in (self.chat, self.dashboard):
            page.setParent(self.pages, Qt.WindowType.Widget)
            page.setStyleSheet(page.styleSheet() + "\nQDialog { background:#21190f; color:#ffe2a0; border:0; border-radius:10px; }")
            self.pages.addWidget(page)
        root.addWidget(self.pages, 1)
        resize_row = QHBoxLayout()
        resize_row.setContentsMargins(0, 0, 2, 0)
        resize_row.addStretch()
        self.resize_grip = QSizeGrip(self)
        resize_row.addWidget(self.resize_grip)
        root.addLayout(resize_row)
        self.pages.currentChanged.connect(self.update_page_actions)
        self.update_page_actions()
        apply_pixel_ui(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "audio_state_label"):
            return
        compact = self.width() < 620
        self.audio_state_label.setVisible(not compact)
        self.brand_status.setVisible(self.width() >= 540)

    def show_page(self, page):
        page_widget = self.chat if page == "chat" else self.dashboard
        page_index = self.pages.indexOf(page_widget)
        self.pages.setCurrentIndex(page_index)
        page_widget.show()
        self.pages.show()
        self.showNormal()
        screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            width = min(max(self.width(), self.minimumWidth()), area.width())
            height = min(max(self.height(), self.minimumHeight()), max(1, area.height() - 150))
            self.resize(width, height)
            self.move(
                area.x() + (area.width() - width) // 2,
                area.y() + 148,
            )
        self.show()
        self.raise_()
        self.activateWindow()
        if page_index == 0:
            self.chat.entry.setFocus()

    def hide_panel(self):
        self.chat.clearFocus()
        self.pages.clearFocus()
        self.chat.hide()
        self.dashboard.hide()
        self.hide()

    def update_page_actions(self, _index=None):
        on_dashboard = self.pages.currentWidget() is self.dashboard
        self.summary_button.setVisible(on_dashboard)
        self.add_app_button.setVisible(on_dashboard)

    def closeEvent(self, event):
        event.ignore()
        self.hide_panel()
