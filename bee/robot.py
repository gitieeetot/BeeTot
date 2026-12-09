"""Bee character animation, desktop behavior, and event handling."""

from __future__ import annotations

from .shared import *
from .services import OpenCodeMonitor
from .chat import ChatWindow
from .dashboard import DashboardWindow, GitToolsDialog
from .panel import CompanionWindow
from .phone_bridge import PhoneCompanionServer
from .ssh_server import OpenSSHManager
from .notepad import NotesWindow
from .code_workspace import BeeCodeWorkspace
from PySide6.QtGui import QCursor
try:
    from PySide6.QtMultimedia import QSoundEffect
except ImportError:  # Audio remains optional on minimal Linux installs.
    QSoundEffect = None

FLIGHT_CYCLES = 2
BEE_DIRECTION_NAMES = ("left", "front", "right")
BEE_SPRITE_PADDING = 4
BEE_SPRITE_SIZE = 24
BEE_PIXEL_SIZE = 4
BEE_WING_FLAP_SPEED = 5.0
# Thirty frames per second keeps the animated desktop companion light on laptop CPUs.
BEE_ANIMATION_INTERVAL_MS = 33
BEE_HOTKEY_POLL_INTERVAL_MS = 33
FLIGHT_PATTERNS = ("oval", "figure_eight", "swoop", "wander")


def _build_bee_sprite():
    grid = [["."] * 16 for _ in range(16)]

    def paint(x, y, color):
        grid[y][x] = color

    def fill(left, top, right, bottom, color):
        for y in range(top, bottom + 1):
            for x in range(left, right + 1):
                paint(x, y, color)

    fill(1, 3, 4, 4, "O")
    fill(2, 2, 4, 3, "W")
    fill(11, 3, 14, 4, "O")
    fill(11, 2, 13, 3, "W")
    # Three bright points and a ruby make the queen's crown legible at sprite size.
    paint(4, 1, "G")
    fill(5, 1, 6, 1, "P")
    fill(7, 0, 8, 0, "W")
    fill(7, 1, 8, 1, "P")
    fill(9, 1, 10, 1, "P")
    paint(11, 1, "G")
    fill(4, 2, 11, 2, "G")
    fill(4, 3, 11, 3, "P")
    paint(5, 2, "W")
    fill(6, 2, 9, 2, "R")
    paint(10, 2, "W")

    body_rows = ((4, 5, 10), (5, 4, 11), *((y, 3, 12) for y in range(6, 13)),
                 (13, 4, 11), (14, 5, 10))
    for y, left, right in body_rows:
        fill(left, y, right, y, "K")
    for y, left, right in body_rows[1:-1]:
        fill(left + 1, y, right - 1, y, "Y")

    fill(5, 5, 10, 5, "T")
    fill(5, 6, 10, 6, "T")
    fill(4, 7, 5, 12, "S")
    fill(10, 7, 11, 12, "S")
    for y in (7, 10, 12):
        fill(4, y, 5, y, "K")
        fill(10, y, 11, y, "K")
    fill(5, 7, 6, 10, "E")
    fill(9, 7, 10, 10, "E")
    fill(6, 8, 6, 8, "A")
    fill(9, 8, 9, 8, "A")
    fill(7, 7, 8, 10, "T")
    paint(7, 8, "C")
    paint(8, 8, "C")
    paint(7, 11, "M")
    paint(8, 11, "M")
    fill(5, 14, 6, 15, "K")
    fill(9, 14, 10, 15, "K")
    paint(3, 7, "T")
    paint(12, 7, "T")
    paint(2, 10, "T")
    paint(13, 10, "T")
    paint(3, 12, "T")
    paint(12, 12, "T")
    return tuple("".join(row) for row in grid)


def _build_bee_side_sprite():
    grid = [["."] * 16 for _ in range(16)]

    def fill(left, top, right, bottom, color):
        for y in range(top, bottom + 1):
            for x in range(left, right + 1):
                grid[y][x] = color

    fill(9, 2, 12, 3, "O")
    fill(10, 2, 11, 2, "W")
    # Keep the side-view crown visible above the brow and wing.
    fill(3, 1, 3, 1, "G")
    fill(4, 1, 5, 1, "P")
    fill(6, 0, 6, 0, "W")
    fill(7, 1, 8, 1, "P")
    fill(9, 1, 9, 1, "G")
    fill(3, 2, 9, 2, "G")
    fill(4, 2, 4, 2, "W")
    fill(7, 2, 7, 2, "R")
    fill(4, 3, 8, 3, "P")
    fill(4, 4, 8, 4, "G")
    for y, left, right in ((5, 4, 11), *((row, 3, 12) for row in range(6, 12)), (12, 4, 11)):
        fill(left, y, right, y, "K")
    for y, left, right in ((5, 5, 10), *((row, 4, 11) for row in range(6, 12)), (12, 5, 10)):
        fill(left, y, right, y, "Y")
    fill(7, 6, 8, 11, "D")
    fill(4, 6, 5, 7, "T")
    fill(4, 7, 4, 8, "E")
    fill(4, 7, 4, 7, "A")
    fill(3, 9, 3, 10, "M")
    fill(5, 12, 6, 13, "K")
    fill(9, 12, 10, 13, "K")
    fill(12, 8, 13, 9, "D")
    fill(2, 6, 2, 7, "T")
    fill(11, 4, 12, 4, "S")
    return tuple("".join(row) for row in grid)


def _mirror_bee_sprite(sprite):
    return tuple(row[::-1] for row in sprite)


def _pad_bee_sprite(sprite):
    blank = "." * BEE_SPRITE_SIZE
    return (
        *((blank,) * BEE_SPRITE_PADDING),
        *(("." * BEE_SPRITE_PADDING) + row + ("." * BEE_SPRITE_PADDING) for row in sprite),
        *((blank,) * BEE_SPRITE_PADDING),
    )


def _direction_from_vector(dx, dy):
    if abs(dx) + abs(dy) < 0.01:
        return "front"
    if abs(dx) <= abs(dy) * 0.45:
        return "front"
    return "left" if dx < 0 else "right"


BEE_SPRITE = _build_bee_sprite()
BEE_SIDE_SPRITE = _build_bee_side_sprite()
BEE_DIRECTION_SPRITES = {
    "left": _pad_bee_sprite(BEE_SIDE_SPRITE),
    "front": _pad_bee_sprite(BEE_SPRITE),
    "right": _pad_bee_sprite(_mirror_bee_sprite(BEE_SIDE_SPRITE)),
}
BEE_COLORS = {
    "K": QColor("#493124"),
    "O": QColor("#624331"),
    "W": QColor("#f2d38a"),
    "T": QColor("#ffe18a"),
    "Y": QColor("#f5bd45"),
    "S": QColor("#d68a2d"),
    "D": QColor("#493124"),
    "E": QColor("#21180c"),
    "C": QColor("#ef9b79"),
    "M": QColor("#39291f"),
    "P": QColor("#b88935"),
    "G": QColor("#f2c766"),
    "A": QColor("#d8a83e"),
    "R": QColor("#b74154"),
}


def _build_bee_direction_images():
    images = {}
    for direction, sprite in BEE_DIRECTION_SPRITES.items():
        wing_candidates = [
            (column, row)
            for row, line in enumerate(sprite)
            for column, color_key in enumerate(line)
            if color_key == "O"
        ]
        center_x = (BEE_SPRITE_SIZE - 1) / 2
        if direction == "front":
            # Front view has a left and right wing; extend both together as they flap.
            wing_tips = (
                min(wing_candidates, key=lambda point: point[0]),
                max(wing_candidates, key=lambda point: point[0]),
            )
        else:
            wing_tips = tuple(
                sorted(
                    wing_candidates,
                    key=lambda point: math.hypot(point[0] - center_x, point[1] - center_x),
                    reverse=True,
                )[:2]
            )
        for wing_frame in range(3):
            image = QImage(
                BEE_SPRITE_SIZE * BEE_PIXEL_SIZE,
                BEE_SPRITE_SIZE * BEE_PIXEL_SIZE,
                QImage.Format.Format_ARGB32_Premultiplied,
            )
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.setPen(Qt.PenStyle.NoPen)
            for row, line in enumerate(sprite):
                for column, color_key in enumerate(line):
                    if color_key == ".":
                        continue
                    painter.fillRect(
                        column * BEE_PIXEL_SIZE,
                        row * BEE_PIXEL_SIZE,
                        BEE_PIXEL_SIZE,
                        BEE_PIXEL_SIZE,
                        BEE_COLORS[color_key],
                    )
            if wing_frame:
                center = (BEE_SPRITE_SIZE - 1) / 2
                for column, row in wing_tips:
                    step_x = 0 if abs(column - center) < 2 else (1 if column > center else -1)
                    step_y = -1  # Lift both wings together during the upstroke.
                    for distance in range(1, wing_frame + 1):
                        target_x = column + step_x * distance
                        target_y = row + step_y * distance
                        if (
                            0 <= target_x < BEE_SPRITE_SIZE
                            and 0 <= target_y < BEE_SPRITE_SIZE
                            and sprite[target_y][target_x] == "."
                        ):
                            painter.fillRect(
                                target_x * BEE_PIXEL_SIZE,
                                target_y * BEE_PIXEL_SIZE,
                                BEE_PIXEL_SIZE,
                                BEE_PIXEL_SIZE,
                                BEE_COLORS["W"],
                            )
                # Add a distinct upper and lower wing pose so the flap reads at 96 px.
                if direction == "front":
                    flap_y = 5 if wing_frame == 1 else 9
                    flap_pixels = ((6, flap_y), (7, flap_y), (16, flap_y), (17, flap_y))
                elif direction == "left":
                    flap_y = 5 if wing_frame == 1 else 8
                    flap_pixels = ((14, flap_y), (15, flap_y), (16, flap_y))
                else:
                    flap_y = 5 if wing_frame == 1 else 8
                    flap_pixels = ((7, flap_y), (8, flap_y), (9, flap_y))
                for target_x, target_y in flap_pixels:
                    if sprite[target_y][target_x] == ".":
                        painter.fillRect(
                            target_x * BEE_PIXEL_SIZE,
                            target_y * BEE_PIXEL_SIZE,
                            BEE_PIXEL_SIZE,
                            BEE_PIXEL_SIZE,
                            BEE_COLORS["W"],
                        )
            painter.end()
            images[(direction, wing_frame)] = image
    return images


BEE_DIRECTION_IMAGES = _build_bee_direction_images()


class HiveDockWidget(QWidget):
    """Auto-expanding, click-through pixel hive anchored to the primary screen."""

    WIDTH = 660
    HEIGHT = 116
    COLLAPSED_WIDTH = 220
    COLLAPSED_HEIGHT = 36
    HIDE_DELAY = 5.0

    def __init__(self, screen):
        super().__init__()
        self.setWindowTitle("Bee Queen Bee Hive")
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.resize(self.WIDTH, self.HEIGHT)
        self.state = "idle"
        self.screen = screen
        self.revealed_height = float(self.COLLAPSED_HEIGHT)
        self.target_height = float(self.COLLAPSED_HEIGHT)
        self._last_tick = time.monotonic()
        self._last_pointer_inside_at = self._last_tick
        self._manual_open_until = 0.0
        self.phase = 0.0
        self._hover_action = ""
        self._click_count = 0
        self._last_click_at = 0.0
        self._triple_hidden = False
        self.agent_status = "MONITOR OFF"
        hive_settings = QSettings("Ki", "KiDesktopAssistant")
        self.agent_status_visible = hive_settings.value(
            "hive_monitor_panel_open", False, type=bool
        )
        self.agent_detail = "Click here to view agent status"
        self.agent_status_color = "#918b7f"
        self.companion = None
        self.robot = None
        self.setMouseTracking(True)
        screen.geometryChanged.connect(self.place_on_screen)
        self.apply_geometry(screen.geometry())
        self.pointer_timer = QTimer(self)
        self.pointer_timer.setInterval(BEE_ANIMATION_INTERVAL_MS)
        self.pointer_timer.timeout.connect(self.advance_expansion)
        self.pointer_timer.start()
        self.show()

    def place_on_screen(self, geometry):
        self.apply_geometry(geometry)

    def apply_geometry(self, geometry):
        x = geometry.x() + (geometry.width() - self.WIDTH) // 2
        height = max(self.COLLAPSED_HEIGHT, round(self.revealed_height))
        width = self.WIDTH if height > self.COLLAPSED_HEIGHT else self.COLLAPSED_WIDTH
        self.setGeometry(x + (self.WIDTH - width) // 2, geometry.y(), width, height)
        self.setMask(QRegion(0, 0, width, height))

    def resting_position(self, pet_size):
        geometry = self.screen.geometry()
        return QPoint(
            geometry.x() + (geometry.width() - pet_size.width()) // 2,
            geometry.y() + 25,
        )

    def expand_for(self):
        if self._triple_hidden:
            return
        now = time.monotonic()
        self._last_pointer_inside_at = now
        self._manual_open_until = now + self.HIDE_DELAY
        self.target_height = float(self.HEIGHT)

    def open_companion(self, page):
        if self.companion is None:
            return
        self.expand_for()
        self.companion.show_page(page)

    def set_agent_status(self, headline, detail, color="#c99a36"):
        values = (headline, detail, color)
        if values == (self.agent_status, self.agent_detail, self.agent_status_color):
            return
        self.agent_status, self.agent_detail, self.agent_status_color = values
        self.update()

    def set_activity(self, state):
        self.state = state
        self.update()

    def advance_expansion(self):
        if self.isHidden():
            return
        now = time.monotonic()
        delta = min(0.1, max(0.001, now - self._last_tick))
        self._last_tick = now
        self.phase = (self.phase + delta * 4.0) % math.tau
        geometry = self.screen.geometry()
        cursor = QCursor.pos()
        center_x = geometry.x() + geometry.width() // 2
        near_top_edge = (
            abs(cursor.x() - center_x) <= self.COLLAPSED_WIDTH // 2
            and geometry.y() - 2 <= cursor.y() <= geometry.y() + 18
        )
        inside_revealed_dock = (
            self.revealed_height > self.COLLAPSED_HEIGHT + 2
            and QRectF(
                geometry.x() + (geometry.width() - self.WIDTH) / 2,
                geometry.y(),
                self.WIDTH,
                self.revealed_height,
            ).contains(cursor)
        )
        pointer_inside = near_top_edge or inside_revealed_dock
        if self._triple_hidden and not near_top_edge and not inside_revealed_dock:
            self._triple_hidden = False
        companion_open = self.companion is not None and self.companion.isVisible()
        if pointer_inside:
            self._last_pointer_inside_at = now
        if not self._triple_hidden and (
            pointer_inside
            or companion_open
            or now < self._manual_open_until
            or now - self._last_pointer_inside_at < self.HIDE_DELAY
        ):
            self.target_height = float(self.HEIGHT)
        else:
            self.target_height = float(self.COLLAPSED_HEIGHT)
        difference = self.target_height - self.revealed_height
        if abs(difference) < 0.6:
            if self.revealed_height != self.target_height:
                self.revealed_height = self.target_height
                self.apply_geometry(geometry)
                self.update()
            self.update()
            return
        self.revealed_height += difference * (1 - math.exp(-15 * delta))
        self.apply_geometry(geometry)
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        # Keep a small status island visible while the full hive is folded.
        if self.height() <= self.COLLAPSED_HEIGHT:
            pill = QRectF(2, 2, self.width() - 4, self.height() - 4)
            painter.setBrush(QColor("#0c0d0e"))
            painter.setPen(QPen(QColor("#37342d"), 1))
            painter.drawRoundedRect(pill, 18, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setFont(QFont("Cascadia Mono", 8, QFont.Weight.Bold))
            painter.setPen(QColor("#e9e5dc"))
            painter.drawText(QRectF(18, 6, 42, 22), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "BEE")
            state_labels = {
                "idle": "READY",
                "sleeping": "RESTING",
                "thinking": "THINKING",
                "listening": "LISTENING",
                "speaking": "SPEAKING",
                "focused": "FOCUS",
                "playing": "PLAYING",
                "happy": "SYNCED",
            }
            collapsed_label = self.agent_status if self.agent_status_visible else state_labels.get(self.state, self.state.upper())
            collapsed_color = self.agent_status_color if self.agent_status_visible else "#9a9b8a"
            painter.fillRect(QRectF(72, 15, 5, 5), QColor(collapsed_color))
            painter.setPen(QColor(collapsed_color))
            painter.setFont(QFont("Cascadia Mono", 7, QFont.Weight.DemiBold))
            compact_status = painter.fontMetrics().elidedText(collapsed_label, Qt.TextElideMode.ElideRight, 88)
            painter.drawText(QRectF(84, 7, 120, 20), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, compact_status)
            return

        painter.setClipRect(QRectF(0, 0, self.width(), self.revealed_height))
        panel = QRectF(3, 2, self.width() - 6, self.HEIGHT - 4)
        painter.setBrush(QColor("#0c0d0e"))
        painter.setPen(QPen(QColor("#37342d"), 2))
        painter.drawRoundedRect(panel, 24, 24)
        painter.setPen(Qt.PenStyle.NoPen)

        # The left side stays typography-first so the dock reads like a quiet control bar.
        painter.setFont(QFont("Cascadia Mono", 9, QFont.Weight.Bold))
        painter.setPen(QColor("#e9e5dc"))
        painter.drawText(QRectF(28, 30, 112, 18), Qt.AlignmentFlag.AlignLeft, "BEE // HIVE")

        state_label = {
            "idle": "READY",
            "sleeping": "RESTING",
            "thinking": "THINKING",
            "listening": "LISTENING",
            "speaking": "SPEAKING",
            "focused": "FOCUS",
            "playing": "PLAYING",
            "happy": "SYNCED",
        }.get(self.state, str(self.state).upper()[:12])
        state_color = QColor("#d5aa55" if self.state not in {"idle", "sleeping"} else "#9a9b8a")
        status_pill = QRectF(27, 54, 116, 23)
        painter.setBrush(QColor("#181918"))
        painter.drawRoundedRect(status_pill, 4, 4)
        painter.setBrush(state_color)
        painter.fillRect(QRectF(36, 63, 5, 5), state_color)
        painter.setPen(QColor("#c6c2b8"))
        painter.setFont(QFont("Cascadia Mono", 8, QFont.Weight.DemiBold))
        painter.drawText(QRectF(48, 56, 86, 20), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, state_label)

        status_rect = QRectF(158, 14, 166, 90)
        status_toggle = QRectF(176, 44, 130, 30)
        if self.agent_status_visible:
            painter.setBrush(QColor("#141617" if self._hover_action != "AGENTS" else "#1a1a18"))
            painter.setPen(QPen(QColor("#30312e"), 1))
            painter.drawRoundedRect(status_rect, 8, 8)
            painter.fillRect(QRectF(168, 22, 3, 3), QColor(self.agent_status_color))
            painter.setPen(QColor("#8f938f"))
            painter.setFont(QFont("Cascadia Mono", 7, QFont.Weight.DemiBold))
            painter.drawText(QRectF(177, 15, 136, 15), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "AGENT STATUS")
            painter.setPen(QColor(self.agent_status_color))
            painter.setFont(QFont("Cascadia Mono", 8, QFont.Weight.Bold))
            painter.drawText(QRectF(168, 34, 148, 16), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.agent_status)
            painter.setPen(QColor("#a6a69e"))
            painter.setFont(QFont("Cascadia Mono", 7, QFont.Weight.Normal))
            detail = painter.fontMetrics().elidedText(self.agent_detail, Qt.TextElideMode.ElideRight, 148)
            painter.drawText(QRectF(168, 51, 148, 16), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, detail)
            hide_button = QRectF(168, 75, 146, 20)
            painter.setBrush(QColor("#191a19" if self._hover_action != "AGENTS" else "#242118"))
            painter.setPen(QPen(QColor("#39352b" if self._hover_action != "AGENTS" else "#80652d"), 1))
            painter.drawRoundedRect(hide_button, 4, 4)
            painter.setPen(QColor("#d8bd7d"))
            painter.setFont(QFont("Cascadia Mono", 7, QFont.Weight.DemiBold))
            painter.drawText(hide_button, Qt.AlignmentFlag.AlignCenter, "HIDE STATUS")
        else:
            painter.setBrush(QColor("#171819" if self._hover_action != "AGENTS" else "#242118"))
            painter.setPen(QPen(QColor("#39352b" if self._hover_action != "AGENTS" else "#80652d"), 1))
            painter.drawRoundedRect(status_toggle, 5, 5)
            painter.setPen(QColor("#c99a36"))
            painter.drawEllipse(QRectF(186, 56, 6, 6))
            painter.setPen(QColor("#e2dfd6"))
            painter.setFont(QFont("Cascadia Mono", 7, QFont.Weight.DemiBold))
            painter.drawText(QRectF(198, 48, 100, 22), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "AGENT STATUS")

        # Compact actions remain in a predictable row at the right edge of the island.
        for rect, label, active in self.action_buttons():
            hovered = label == self._hover_action
            if hovered or active:
                painter.setBrush(QColor("#211f1a"))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(rect, 7, 7)
            painter.setPen(QColor("#e1c37f" if hovered or active else "#b9b8b2"))
            painter.setFont(QFont("Cascadia Mono", 7, QFont.Weight.Medium))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label.title())

    def mouseMoveEvent(self, event):
        point = event.position()
        self._last_pointer_inside_at = time.monotonic()
        self.expand_for()
        status_area = QRectF(158, 14, 166, 90)
        status_toggle = QRectF(176, 44, 130, 30)
        status_target = status_area if self.agent_status_visible else status_toggle
        if status_target.contains(point):
            action = "AGENTS"
        else:
            action = next(
                (label for rect, label, _active in self.action_buttons() if rect.contains(point)),
                "",
            )
        if action != self._hover_action:
            self._hover_action = action
            self.update()
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if action else Qt.CursorShape.ArrowCursor
        )
        super().mouseMoveEvent(event)

    @classmethod
    def action_buttons(cls):
        top = cls.HEIGHT - 49
        return (
            (QRectF(340, top, 43, 30), "Chat", False),
            (QRectF(387, top, 46, 30), "Panel", False),
            (QRectF(437, top, 46, 30), "Notes", False),
            (QRectF(487, top, 46, 30), "Code", False),
            (QRectF(537, top, 46, 30), "Audio", False),
            (QRectF(587, top, 46, 30), "Link", False),
        )

    def _count_triple_click(self, event):
        now = time.monotonic()
        self._click_count = self._click_count + 1 if now - self._last_click_at <= 0.62 else 1
        self._last_click_at = now
        if self._click_count < 3:
            return False
        self._click_count = 0
        self._triple_hidden = True
        self._manual_open_until = 0.0
        self._last_pointer_inside_at = now - self.HIDE_DELAY
        self.target_height = float(self.COLLAPSED_HEIGHT)
        self.update()
        event.accept()
        return True

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._count_triple_click(event):
            return
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton and self.robot is not None:
            self.robot.show_companion_tools(event.globalPosition().toPoint())
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._count_triple_click(event):
            return
        point = event.position()
        status_rect = QRectF(158, 14, 166, 90)
        status_toggle = QRectF(176, 44, 130, 30)
        hide_button = QRectF(168, 75, 146, 20)
        if self.agent_status_visible and status_rect.contains(point):
            if hide_button.contains(point):
                self.agent_status_visible = False
                QSettings("Ki", "KiDesktopAssistant").setValue(
                    "hive_monitor_panel_open", False
                )
            else:
                self.open_companion("controls")
            self.update()
            event.accept()
            return
        if not self.agent_status_visible and status_toggle.contains(point):
            self.agent_status_visible = True
            QSettings("Ki", "KiDesktopAssistant").setValue(
                "hive_monitor_panel_open", True
            )
            self.update()
            event.accept()
            return
        for rect, label, _active in self.action_buttons():
            if not rect.contains(point):
                continue
            self._last_pointer_inside_at = time.monotonic()
            if label == "Chat":
                self.open_companion("chat")
            elif label == "Panel":
                self.open_companion("controls")
            elif label == "Audio" and self.robot is not None:
                self.robot.open_dashboard_audio_settings()
            elif label == "Notes" and self.robot is not None:
                self.robot.open_notes()
            elif label == "Code" and self.robot is not None:
                self.robot.open_code_workspace()
            elif label == "Link" and self.robot is not None:
                self.robot.open_dashboard_phone_companion()
            event.accept()
            return
        super().mousePressEvent(event)


class RobotWidget(QWidget):
    """Draggable companion face with expressive single- and double-click reactions."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Bee Starter")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(104, 104)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAcceptDrops(True)
        self._docked_corner = None
        self._position_animation = None
        self.state = "idle"
        self.phase = 0.0
        self._drag_offset = None
        self._press_global = None
        self._dragging = False
        self._drag_target_position = None
        self._drag_settling_start = None
        self._drag_settling_target = None
        self._drag_settling_started = 0.0
        self._drag_settling_duration = 0.16
        self._drag_release_pointer = None
        self._user_placed = False
        self._hotkey_down = False
        self._pet_sleep_hotkey_down = False
        self._pet_sleeping = False
        self._pet_sleep_position = None
        self._stop_hotkey_down = False
        self._click_through_hotkey_down = False
        self._context_hotkey_down = False
        self._pet_input_override = None
        self._pet_click_through_user = False
        self._pet_click_through_active = False
        self._quit_requested = False
        self.activity_mode = "idle"
        self._behavior_target = None
        self._last_motion_at = time.monotonic()
        self._last_animation_at = self._last_motion_at
        self._last_pointer_position = QCursor.pos()
        self._last_pointer_at = self._last_motion_at
        self._curiosity_gaze = (0.0, 0.0)
        self._curiosity_until = 0.0
        self._next_curiosity_at = time.monotonic() + random.uniform(5.0, 9.0)
        self._last_foreground_title = ""
        self._next_play_target = 0.0
        self._flight_direction = "front"
        self._flight_direction_from = "front"
        self._flight_turn_started = time.monotonic()
        self._transition_kind = None
        self._transition_started = 0.0
        self._transition_duration = 0.0
        self.expression = "excited"
        self.expression_until = time.monotonic() + 1.8
        self._click_fx_until = 0.0
        self._click_fx_kind = "spark"
        self.music_singing = False
        self._random_dance_until = 0.0
        self._next_random_dance = time.monotonic() + random.uniform(20, 40)
        self._idle_pose = None
        self._idle_pose_until = 0.0
        self._next_idle_pose = time.monotonic() + random.uniform(20, 34)
        self._flight_origin = None
        self._flight_destination = None
        self._flight_started = 0.0
        self._flight_duration = 0.0
        self._flight_pattern = "oval"
        self._flight_bank = 0.0
        self._flight_bank_target = 0.0
        self._next_buzz_at = time.monotonic() + random.uniform(35.0, 65.0)
        self._next_idle_chirp_at = time.monotonic() + random.uniform(90.0, 150.0)
        self.idle_expression = "neutral"
        self._next_idle_expression = time.monotonic() + random.uniform(6, 12)
        self._idle_expression_until = 0.0
        self.gaze_x = 0.0
        self.gaze_y = 0.0
        self._last_drag_global = None
        self._next_device_sample_at = time.monotonic() + 3.0
        self._last_cpu_times = None
        self.device_mood = "neutral"
        self.battery_percent = 255
        self.audio_ready = False
        self.audio_connecting = False
        self.audio_status = "off"
        self.audio_source_status = ""
        self.drag_hover = False
        self.eating_until = 0.0
        self._next_blink = time.monotonic() + random.uniform(3.0, 6.0)
        self._blink_until = 0.0
        screen = QApplication.primaryScreen()
        settings = QSettings("Ki", "KiDesktopAssistant")
        self.hive_dock = HiveDockWidget(screen) if screen else None
        self.hive_dock_enabled = settings.value(
            "hive_dock_enabled",
            settings.value("flower_dock_enabled", True, type=bool),
            type=bool,
        )
        if self.hive_dock and not self.hive_dock_enabled:
            self.hive_dock.hide()
        self.desktop_context_enabled = settings.value(
            "desktop_context_enabled", True, type=bool
        )
        self._pet_click_through_user = settings.value(
            "pet_click_through", False, type=bool
        )
        self.chat = ChatWindow(self.set_state, self.react)
        self.notes_window = None
        self.code_workspace = None
        self.bee_settings = QSettings("Ki", "KiDesktopAssistant")
        self.chat.audio_ready_callback = self.set_audio_ready
        self.chat.music_state_callback = self.set_music_singing
        self.agent_monitor = OpenCodeMonitor()
        self.phone_bridge = PhoneCompanionServer()
        self.phone_bridge.agent_monitor = self.agent_monitor
        self.phone_bridge.chat_received.connect(self.chat.show_phone_conversation)
        self.phone_bridge.speak_requested.connect(self.chat.speak_phone_reply)
        self.phone_bridge.vscode_context_requested.connect(self.chat.get_vscode_selection_for_phone)
        self.ssh_manager = OpenSSHManager(self)
        self.dashboard = DashboardWindow(self.chat, self.agent_monitor)
        self.dashboard.quit_callback = self.request_quit
        self.dashboard.phone_bridge = self.phone_bridge
        self.dashboard.ssh_manager = self.ssh_manager
        self.companion = CompanionWindow(self.chat, self.dashboard)
        if self.hive_dock:
            self.hive_dock.robot = self
            self.hive_dock.companion = self.companion
        self.hive_status_timer = QTimer(self)
        self.hive_status_timer.setInterval(1_500)
        self.hive_status_timer.timeout.connect(self.refresh_hive_agent_status)
        self.hive_status_timer.start()
        self.refresh_hive_agent_status()
        self.chat.dashboard_navigation_callback = lambda: self.show_companion("controls")
        self.chat.dashboard_settings_callback = self.open_dashboard_audio_settings
        self.buzz_effect = None
        if QSoundEffect is not None:
            buzz_file = Path(__file__).resolve().parent / "assets" / "bee_buzz.wav"
            if buzz_file.is_file():
                self.buzz_effect = QSoundEffect(self)
                self.buzz_effect.setSource(QUrl.fromLocalFile(str(buzz_file)))
                self.buzz_effect.setVolume(0.12)
        self.dashboard.chat_navigation_callback = lambda: self.show_companion("chat")
        self.animator = QTimer(self)
        self.animator.setInterval(BEE_ANIMATION_INTERVAL_MS)
        self.animator.timeout.connect(self.animate)
        self.animator.start()
        self.context_timer = QTimer(self)
        self.context_timer.setInterval(4_000)
        self.context_timer.timeout.connect(self.poll_desktop_context)
        if self.desktop_context_enabled and sys.platform == "win32":
            self.context_timer.start()
            QTimer.singleShot(500, self.poll_desktop_context)
        self.hotkey_timer = QTimer(self)
        self.hotkey_timer.setInterval(BEE_HOTKEY_POLL_INTERVAL_MS)
        self.hotkey_timer.timeout.connect(self.poll_hold_to_talk)
        if sys.platform == "win32":
            self.hotkey_timer.start()
        self.apply_pet_input_mode()
        if screen:
            area = screen.availableGeometry()
            saved_corner = QSettings("Ki", "KiDesktopAssistant").value("robot_docked_corner", "")
            if saved_corner in {"top_left", "top_right", "bottom_left", "bottom_right"}:
                self._docked_corner = saved_corner
                self.move(self.dock_position(area, saved_corner))
            elif self.hive_dock_enabled and self.hive_dock:
                self.move(self.hive_dock.resting_position(self.size()))
                self.hive_dock.expand_for()
            else:
                self.move(self.clamp_to_safe_area(
                    QPoint(area.right() - self.width() - 36, area.bottom() - self.height() - 44),
                    screen,
                ))
        QTimer.singleShot(1800, self.start_ssh_if_enabled)

    def start_ssh_if_enabled(self):
        settings = QSettings("Ki", "KiDesktopAssistant")
        status = self.ssh_manager.status()
        tailscale = (
            f"connected at {status.tailscale_ipv4}"
            if status.tailscale_ipv4
            else status.tailscale_state.lower()
        )
        self.setToolTip(f"Tailscale {tailscale}; OpenSSH Server {'installed' if status.installed else 'not installed'}.")
        if not settings.value("start_ssh_with_ki", False, type=bool):
            return
        if status.error:
            QMessageBox.warning(self, "OpenSSH Server status", status.error)
            return
        if not status.installed:
            QMessageBox.warning(
                self,
                "OpenSSH Server is not installed",
                "Start-with-Bee is enabled, but Windows OpenSSH Server is missing. Install it from Settings → System → Optional features.",
            )
            return
        if status.running and settings.value("ssh_firewall_configured", False, type=bool):
            return
        try:
            port = int(settings.value("ssh_port", "22"))
        except (TypeError, ValueError):
            QMessageBox.warning(self, "Invalid SSH port", "Set an SSH port between 1 and 65535 in Bee's phone companion.")
            return
        if not 1 <= port <= 65535:
            QMessageBox.warning(self, "Invalid SSH port", "Set an SSH port between 1 and 65535 in Bee's phone companion.")
            return
        self.ssh_manager.operation_finished.connect(self.on_ssh_startup_finished)
        if not self.ssh_manager.start_async(port):
            self.ssh_manager.operation_finished.disconnect(self.on_ssh_startup_finished)

    def on_ssh_startup_finished(self, action, succeeded, message):
        if action != "start":
            return
        self.ssh_manager.operation_finished.disconnect(self.on_ssh_startup_finished)
        if succeeded:
            QSettings("Ki", "KiDesktopAssistant").setValue("ssh_firewall_configured", True)
            self.setToolTip(message)
        else:
            QMessageBox.warning(self, "Could not start OpenSSH Server", message)

    def open_chat(self):
        self.show_companion("chat")

    def open_notes(self):
        if self.notes_window is None:
            self.notes_window = NotesWindow(self)
        self.notes_window.show()
        self.notes_window.raise_()
        self.notes_window.activateWindow()

    def open_code_workspace(self):
        if self.code_workspace is None:
            self.code_workspace = BeeCodeWorkspace(self, self)
        self.code_workspace.show()
        self.code_workspace.raise_()
        self.code_workspace.activateWindow()

    def open_dashboard(self):
        self.show_companion("controls")

    def react_to_tap(self):
        self._click_fx_kind = random.choice(("spark", "wave", "heart"))
        self._click_fx_until = time.monotonic() + 0.72
        self.react(random.choice(("happy", "wink", "curious", "excited")), 0.9)

    def clamp_to_safe_area(self, position, screen=None):
        screen = screen or QApplication.screenAt(
            position + QPoint(self.width() // 2, self.height() // 2)
        ) or QApplication.primaryScreen()
        if screen is None:
            return position
        area = screen.availableGeometry()
        margin_x = min(28, max(0, (area.width() - self.width()) // 2))
        margin_y = min(28, max(0, (area.height() - self.height()) // 2))
        min_x = area.left() + margin_x
        max_x = area.right() - self.width() + 1 - margin_x
        min_y = area.top() + margin_y
        max_y = area.bottom() - self.height() + 1 - margin_y
        return QPoint(
            max(min_x, min(position.x(), max_x)),
            max(min_y, min(position.y(), max_y)),
        )

    def choose_idle_flight_destination(self, origin):
        """Pick a safe resting spot on Bee's current monitor for the next flight."""
        center = origin + QPoint(self.width() // 2, self.height() // 2)
        screen = QApplication.screenAt(center) or QApplication.primaryScreen()
        if screen is None:
            return origin
        area = screen.availableGeometry()
        margin = 42
        min_x = area.left() + margin
        max_x = max(min_x, area.right() - self.width() + 1 - margin)
        min_y = area.top() + margin
        max_y = max(min_y, area.bottom() - self.height() + 1 - margin)

        # Avoid tiny hops so each flight has a clear takeoff, journey, and landing.
        destination = origin
        for _attempt in range(12):
            candidate = QPoint(random.randint(min_x, max_x), random.randint(min_y, max_y))
            destination = self.clamp_to_safe_area(candidate, screen)
            if math.hypot(destination.x() - origin.x(), destination.y() - origin.y()) > 220:
                break
        return destination

    def update_flight_direction(self, dx, dy):
        if abs(dx) + abs(dy) >= 1:
            self._flight_bank_target = max(-8.0, min(8.0, dx * 0.18))
            direction = _direction_from_vector(dx, dy)
            if direction != self._flight_direction:
                self._flight_direction_from = self._flight_direction
                self._flight_direction = direction
                self._flight_turn_started = time.monotonic()

    def clamp_to_drag_area(self, position, screen=None):
        screen = screen or QApplication.screenAt(
            position + QPoint(self.width() // 2, self.height() // 2)
        ) or QApplication.primaryScreen()
        if screen is None:
            return position
        area = screen.availableGeometry()
        half_width = self.width() // 2
        half_height = self.height() // 2
        return QPoint(
            max(area.left() - half_width, min(position.x(), area.right() + 1 - half_width)),
            max(area.top() - half_height, min(position.y(), area.bottom() + 1 - half_height)),
        )

    def dock_position(self, area, corner):
        half_width = self.width() // 2
        half_height = self.height() // 2
        return QPoint(
            area.left() - half_width if corner.endswith("left") else area.right() + 1 - half_width,
            area.top() - half_height if corner.startswith("top") else area.bottom() + 1 - half_height,
        )

    def snap_to_nearest_corner(self, pointer_position):
        screen = QApplication.screenAt(pointer_position) or QApplication.screenAt(
            self.frameGeometry().center()
        ) or QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        targets = {
            corner: self.dock_position(area, corner)
            for corner in ("top_left", "top_right", "bottom_left", "bottom_right")
        }
        corner, target = min(
            targets.items(),
            key=lambda item: math.hypot(self.x() - item[1].x(), self.y() - item[1].y()),
        )
        distance = math.hypot(self.x() - target.x(), self.y() - target.y())
        if distance > max(self.width(), self.height()) * 1.65:
            self._docked_corner = None
            QSettings("Ki", "KiDesktopAssistant").remove("robot_docked_corner")
            self.move(self.clamp_to_safe_area(self.pos(), screen))
            self.update()
            return
        self._docked_corner = corner
        QSettings("Ki", "KiDesktopAssistant").setValue("robot_docked_corner", corner)
        self._position_animation = QPropertyAnimation(self, b"pos", self)
        self._position_animation.setDuration(240)
        self._position_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._position_animation.setStartValue(self.pos())
        self._position_animation.setEndValue(target)
        self._position_animation.start()
        self.update()

    def interrupt_idle_pose(self, expression="surprised"):
        was_flying = self._flight_origin is not None
        if was_flying:
            # Keep her at the point where the user greeted or picked her up.
            self.react(expression, 1.0)
        self._flight_origin = None
        self._flight_destination = None
        self._flight_started = 0.0
        self._flight_duration = 0.0
        self._idle_pose = None
        self._idle_pose_until = 0.0

    def finish_idle_pose(self):
        # Complete the journey at its destination instead of flying back to takeoff.
        if self._flight_destination is not None:
            self.move(self.clamp_to_safe_area(self._flight_destination))
        self._flight_origin = None
        self._flight_destination = None
        self._flight_started = 0.0
        self._flight_duration = 0.0
        self._idle_pose = None
        self._idle_pose_until = 0.0

    def handle_face_double_click(self):
        self.react("surprised", 0.8)
        if self.companion.isMinimized():
            return
        page = "controls" if self.companion.isVisible() else "chat"
        self.show_companion(page)

    def show_companion(self, page):
        panel_width = self.companion.width()
        panel_height = self.companion.height()
        screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            x = self.x() + self.width() + 12
            if x + panel_width > area.right():
                x = self.x() - panel_width - 12
            x = max(area.left(), min(x, area.right() - panel_width))
            y = max(area.top(), min(self.y() - 8, area.bottom() - panel_height))
            self.companion.move(x, y)
        self.companion.show_page(page)

    def play_entrance_glitch(self, position=None):
        if self._pet_sleeping:
            return
        screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
        if screen is None:
            if position is not None:
                self.move(position)
            self.show()
            return
        if position is not None:
            self.move(self.clamp_to_safe_area(position, screen))
        elif self.hive_dock_enabled and self.hive_dock:
            self.move(self.hive_dock.resting_position(self.size()))
            self.hive_dock.expand_for()
        self._transition_kind = "entrance"
        self._transition_started = time.monotonic()
        self._transition_duration = 0.85
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.react("surprised", 1.0)

    def open_dashboard_audio_settings(self):
        self.dashboard.open_audio_settings()

    def open_dashboard_phone_companion(self):
        # The chat companion stays topmost by design, so temporarily clear it
        # out of the way while the modal phone-link window is open.
        companion_was_visible = self.companion.isVisible()
        dashboard_was_visible = self.dashboard.isVisible()
        if companion_was_visible:
            self.companion.hide()
        self.dashboard.show()
        self.dashboard.raise_()
        self.dashboard.activateWindow()
        self.dashboard.open_phone_companion()
        if companion_was_visible:
            self.companion.show()
            self.companion.raise_()
            self.companion.activateWindow()
        if not dashboard_was_visible:
            self.dashboard.hide()

    def handle_launch_hotkey(self):
        """Close Bee from its app-level shortcut, even if an animation is paused."""
        self.request_quit()
        # The animation usually exits after fading; keep shutdown reliable if its timer paused.
        QTimer.singleShot(700, QApplication.quit)

    def toggle_pet_sleep(self):
        """Hide or wake the desktop bee without stopping Bee's other features."""
        if not self._pet_sleeping:
            self._pet_sleeping = True
            self._pet_sleep_position = self.pos()
            self.animator.stop()
            self.hide()
            return

        self._pet_sleeping = False
        restore_position = self._pet_sleep_position
        self._pet_sleep_position = None
        self.animator.start()
        self.play_entrance_glitch(restore_position)
        self.setToolTip("Bee is awake. Press Ctrl+Alt+B to let Bee sleep.")

    def request_quit(self):
        if self._quit_requested:
            return
        self._quit_requested = True
        if self.hive_dock:
            self.hive_dock.hide()
        self.companion.hide()
        self.dashboard.hide()
        self.chat.stop_spoken_reply()
        if self.chat.voice_worker is not None and self.chat.voice_worker.isRunning():
            self.chat.voice_worker.stop_listening()
        if not self.isVisible():
            QApplication.quit()
            return
        self._transition_kind = "exit"
        self._transition_started = time.monotonic()
        self._transition_duration = 0.55
        self.setToolTip("Bee is powering down…")

    def react(self, expression, duration=1.8):
        """Show a short, friendly expression in response to an app event."""
        self.expression = expression
        self.expression_until = time.monotonic() + duration
        self.update()

    def set_audio_ready(self, status, source_names=""):
        self.audio_status = status if status in {"connecting", "ready", "off", "error"} else "off"
        self.audio_connecting = status == "connecting"
        self.audio_ready = status == "ready"
        self.audio_source_status = source_names
        self.update()
        self.setToolTip(self.state_tooltip())

    def set_music_singing(self, playing):
        playing = bool(playing)
        if playing != self.music_singing:
            self._random_dance_until = 0.0
            self._next_random_dance = time.monotonic() + random.uniform(20, 40)
            self.interrupt_idle_pose("surprised")
            self._next_idle_pose = time.monotonic() + random.uniform(20, 34)
        self.music_singing = playing
        self.update_hive_activity()
        if self.music_singing:
            self.react("excited", 1.1)
        self.update()
        self.setToolTip(self.state_tooltip())

    def set_state(self, state):
        if state != "idle":
            if self.isHidden() and not self._pet_sleeping:
                self.show()
                self.raise_()
                self.animator.start()
            self._random_dance_until = 0.0
            self._next_random_dance = time.monotonic() + random.uniform(20, 40)
            self.interrupt_idle_pose("concerned")
            self._next_idle_pose = time.monotonic() + random.uniform(20, 34)
            if self.expression == "sleepy":
                self.expression = None
        self.state = state
        self.update_hive_activity()
        self.setToolTip(self.state_tooltip())
        self.update()

    def update_hive_activity(self):
        if self.hive_dock:
            if self.state != "idle":
                activity = self.state
            elif self.activity_mode == "sleeping":
                activity = "sleeping"
            elif self.activity_mode in {"coding", "playing"}:
                activity = "focused" if self.activity_mode == "coding" else "playing"
            else:
                activity = "happy" if self.music_singing else "idle"
            self.hive_dock.set_activity(activity)

    def refresh_hive_agent_status(self):
        """Show a compact OpenCode monitor summary in the hive without polling rapidly."""
        if not self.hive_dock or not self.agent_monitor:
            return
        snapshot = self.agent_monitor.agent_snapshot()
        if not snapshot.get("enabled"):
            self.hive_dock.set_agent_status("MONITOR OFF", "Click here to view agent status", "#918b7f")
            return

        permissions = snapshot.get("permissions", [])
        if permissions:
            permission = permissions[0]
            count = len(permissions)
            title = permission.get("title") or permission.get("type") or "Agent permission"
            self.hive_dock.set_agent_status(
                f"NEEDS REVIEW · {count}",
                title,
                "#e0a360",
            )
            return

        sessions = snapshot.get("sessions", [])
        active_states = {"working", "running", "busy", "in_progress", "thinking"}
        active = [session for session in sessions if str(session.get("status", "")).lower() in active_states]
        session = (active or sessions)[0] if sessions else None
        if session is None:
            self.hive_dock.set_agent_status("MONITOR READY", "Waiting for OpenCode activity", "#9b9b8d")
        else:
            status = str(session.get("status", "idle")).upper().replace("_", " ")
            headline = f"AGENT {status}"[:22]
            project = Path(str(session.get("project", ""))).name or str(session.get("project", ""))
            title = str(session.get("title", "")).strip()
            detail = f"{project} · {title}" if project and title else project or title or "OpenCode session"
            color = "#d5aa55" if session in active else "#9b9b8d"
            if status == "ERROR":
                color = "#d98266"
            self.hive_dock.set_agent_status(headline, detail, color)

    def poll_desktop_context(self):
        if not self.desktop_context_enabled or sys.platform != "win32" or self._quit_requested:
            return

        class LastInputInfo(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

        user32 = ctypes.windll.user32
        user32.GetLastInputInfo.argtypes = (ctypes.POINTER(LastInputInfo),)
        user32.GetLastInputInfo.restype = wintypes.BOOL
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
        user32.GetWindowTextW.restype = ctypes.c_int
        ctypes.windll.kernel32.GetTickCount.restype = wintypes.DWORD
        info = LastInputInfo()
        info.cbSize = ctypes.sizeof(info)
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return
        idle_ms = (ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF

        window = user32.GetForegroundWindow()
        title_length = user32.GetWindowTextLengthW(window)
        title = ""
        if title_length:
            title_buffer = ctypes.create_unicode_buffer(min(title_length + 1, 512))
            user32.GetWindowTextW(window, title_buffer, len(title_buffer))
            title = title_buffer.value.casefold()
        if title and self._last_foreground_title and title != self._last_foreground_title:
            self._curiosity_gaze = (
                random.uniform(-3.0, 3.0),
                random.uniform(-2.0, 2.0),
            )
            self.react("curious", 1.8)
        self._last_foreground_title = title

        if idle_ms >= 5 * 60 * 1_000:
            mode = "sleeping"
        elif "visual studio code" in title or "vscode" in title:
            mode = "coding"
        elif "youtube" in title:
            mode = "playing"
        else:
            mode = "idle"
        self.update_desktop_mode(mode)

    def update_desktop_mode(self, mode):
        if mode not in {"idle", "coding", "playing", "sleeping"}:
            return
        changed = mode != self.activity_mode
        if changed:
            self.activity_mode = mode
            # A new foreground activity can reclaim Bee after a user has placed her.
            self._user_placed = False
            self._next_play_target = 0.0
            self._random_dance_until = 0.0
            self._idle_pose = None
            self._flight_origin = None
            self._flight_destination = None
            self.update_hive_activity()
            self.update()
            self.apply_pet_input_mode()
        if mode != "sleeping" and self.isHidden():
            self.show()
            self.raise_()
            self.animator.start()
        if self.state != "idle" or self._docked_corner or self._drag_offset is not None:
            return
        if self._user_placed:
            self._behavior_target = None
            return

        screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        if mode == "coding":
            target = QPoint(
                area.center().x() - self.width() // 2,
                area.top() + HiveDockWidget.HEIGHT + 14,
            )
        elif mode == "sleeping":
            target = (
                self.hive_dock.resting_position(self.size())
                if self.hive_dock_enabled and self.hive_dock
                else QPoint(area.center().x() - self.width() // 2, area.top() + 4)
            )
            if self.hive_dock_enabled and self.hive_dock:
                self.hive_dock.expand_for()
            self.react("sleepy", 60 * 60)
        elif mode == "playing":
            if changed or time.monotonic() >= self._next_play_target:
                margin = 48
                max_x = max(area.left() + margin, area.right() - self.width() - margin)
                max_y = max(area.top() + 112, area.bottom() - self.height() - margin)
                target = QPoint(
                    random.randint(area.left() + margin, max_x),
                    random.randint(area.top() + 112, max_y),
                )
                self._next_play_target = time.monotonic() + random.uniform(18, 30)
            else:
                return
        else:
            self._behavior_target = None
            self._last_motion_at = time.monotonic()
            return
        self._behavior_target = self.clamp_to_safe_area(target, screen)
        if changed and mode != "sleeping":
            self.expression = "curious" if mode == "coding" else "excited"
            self.expression_until = time.monotonic() + 3.0

    def state_tooltip(self):
        if self.audio_connecting:
            return f"Starting audio input · {self.audio_source_status.upper()}"
        if self.audio_ready:
            listening = " · Bee is listening" if self.state == "listening" else ""
            return f"Audio ready · {self.audio_source_status.upper()}{listening}"
        if self.audio_status == "error":
            return "Audio input could not start · check the microphone and privacy settings"
        if self.music_singing and self.state == "idle":
            return "Bee is dancing and singing along · use the dashboard Play/Pause control to stop"
        labels = {
            "idle": "Bee is ready",
            "listening": "Bee is listening",
            "thinking": "Bee is thinking",
            "speaking": "Bee is speaking",
        }
        activity = {
            "charging": f"Laptop is charging · {self.battery_percent}%",
            "low_battery": f"Laptop battery is low · {self.battery_percent}%",
            "busy": "Laptop is busy",
            "idle": "Laptop is mostly idle",
            "neutral": "Laptop activity is moderate",
        }.get(self.device_mood, "")
        description = labels.get(self.state, "Bee")
        if self.audio_status == "off":
            description += " · audio input off"
        if activity:
            description += f" · {activity}"
        return description

    def sample_laptop_status(self):
        if sys.platform != "win32":
            return
        class PowerStatus(ctypes.Structure):
            _fields_ = [
                ("ACLineStatus", wintypes.BYTE),
                ("BatteryFlag", wintypes.BYTE),
                ("BatteryLifePercent", wintypes.BYTE),
                ("SystemStatusFlag", wintypes.BYTE),
                ("BatteryLifeTime", wintypes.DWORD),
                ("BatteryFullLifeTime", wintypes.DWORD),
            ]

        try:
            status = PowerStatus()
            if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
                return
            previous = self.device_mood
            self.battery_percent = status.BatteryLifePercent
            if status.BatteryLifePercent != 255 and status.BatteryLifePercent <= 15 and status.ACLineStatus != 1:
                self.device_mood = "low_battery"
            elif status.ACLineStatus == 1 and status.BatteryLifePercent != 255 and status.BatteryLifePercent < 100:
                self.device_mood = "charging"
            else:
                self.device_mood = "neutral"

            class FileTime(ctypes.Structure):
                _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]

            idle_time, kernel_time, user_time = FileTime(), FileTime(), FileTime()
            get_times = ctypes.windll.kernel32.GetSystemTimes
            if get_times(ctypes.byref(idle_time), ctypes.byref(kernel_time), ctypes.byref(user_time)):
                def as_int(value):
                    return (value.high << 32) | value.low
                current = (as_int(idle_time), as_int(kernel_time), as_int(user_time))
                if self._last_cpu_times is not None:
                    old_idle, old_kernel, old_user = self._last_cpu_times
                    idle_delta = current[0] - old_idle
                    total_delta = (current[1] - old_kernel) + (current[2] - old_user)
                    if total_delta > 0 and self.device_mood not in ("charging", "low_battery"):
                        load = 100 * (total_delta - idle_delta) / total_delta
                        self.device_mood = "busy" if load >= 75 else "idle" if load <= 20 else "neutral"
                self._last_cpu_times = current
            if self.state == "idle" and previous != self.device_mood:
                self.update()
            self.setToolTip(self.state_tooltip())
        except (AttributeError, OSError, TypeError, ValueError):
            pass

    def animate(self):
        now = time.monotonic()
        frame_delta = min(0.1, max(0.001, now - self._last_animation_at))
        self._last_animation_at = now
        self.phase = (self.phase + 0.14 * frame_delta / 0.04) % math.tau
        pointer = QCursor.pos()
        pointer_delta = pointer - self._last_pointer_position
        pointer_elapsed = max(0.001, now - self._last_pointer_at)
        pointer_speed = math.hypot(pointer_delta.x(), pointer_delta.y()) / pointer_elapsed
        self._last_pointer_position = pointer
        self._last_pointer_at = now
        pet_center = self.frameGeometry().center()
        pointer_x = pointer.x() - pet_center.x()
        pointer_y = pointer.y() - pet_center.y()
        pointer_distance = math.hypot(pointer_x, pointer_y)
        if (
            self.state == "idle"
            and self.activity_mode == "idle"
            and now >= self._next_curiosity_at
        ):
            self._curiosity_until = now + random.uniform(1.5, 3.5)
            self._curiosity_gaze = (
                random.uniform(-3.0, 3.0),
                random.uniform(-2.0, 2.0),
            )
            self._next_curiosity_at = self._curiosity_until + random.uniform(14.0, 26.0)
            self.react("curious", self._curiosity_until - now)
        if pointer_distance < 320:
            gaze_target_x = max(-3.0, min(3.0, pointer_x / 45))
            gaze_target_y = max(-2.0, min(2.0, pointer_y / 55))
        elif now < self._curiosity_until:
            gaze_target_x, gaze_target_y = self._curiosity_gaze
        elif self.state == "thinking":
            gaze_target_x, gaze_target_y = 1.6, -1.3
        elif self.state == "speaking":
            gaze_target_x, gaze_target_y = 0.0, -0.5
        elif self.expression in {"curious", "surprised"}:
            gaze_target_x, gaze_target_y = -1.5, -0.8
        else:
            gaze_target_x = gaze_target_y = 0.0
        gaze_response = 1 - math.exp(-10 * frame_delta)
        self.gaze_x += (gaze_target_x - self.gaze_x) * gaze_response
        self.gaze_y += (gaze_target_y - self.gaze_y) * gaze_response
        if self._idle_pose != "fly" and self._behavior_target is None and not self._dragging:
            self._flight_bank_target = 0.0
        bank_response = 1 - math.exp(-5.0 * frame_delta)
        self._flight_bank += (self._flight_bank_target - self._flight_bank) * bank_response
        if pointer_speed > 1_400 and self.frameGeometry().contains(pointer):
            self.react("surprised", 0.55)
        if self._dragging and self._drag_target_position is not None:
            # Ease toward the latest mouse point so fast input does not make Bee jitter.
            current = self.pos()
            target = self._drag_target_position
            dx, dy = target.x() - current.x(), target.y() - current.y()
            response = 1.0 - math.exp(-24.0 * frame_delta)
            next_position = QPoint(round(current.x() + dx * response), round(current.y() + dy * response))
            self.update_flight_direction(next_position.x() - current.x(), next_position.y() - current.y())
            screen = QApplication.screenAt(target + QPoint(self.width() // 2, self.height() // 2))
            self.move(self.clamp_to_drag_area(next_position, screen))
        elif self._drag_settling_target is not None and self._drag_settling_start is not None:
            # Let the last eased movement finish before deciding whether to dock at an edge.
            progress = min(1.0, (now - self._drag_settling_started) / self._drag_settling_duration)
            eased = progress * progress * (3 - 2 * progress)
            start, target = self._drag_settling_start, self._drag_settling_target
            settled = QPoint(
                round(start.x() + (target.x() - start.x()) * eased),
                round(start.y() + (target.y() - start.y()) * eased),
            )
            self.move(self.clamp_to_drag_area(settled))
            if progress >= 1.0:
                pointer_at_release = self._drag_release_pointer or self.frameGeometry().center()
                self._drag_settling_start = None
                self._drag_settling_target = None
                self._drag_release_pointer = None
                self.snap_to_nearest_corner(pointer_at_release)
        if self._behavior_target is not None and not self._docked_corner and self._drag_offset is None:
            dt = min(0.1, max(0.001, now - self._last_motion_at))
            self._last_motion_at = now
            current = self.pos()
            delta_x = self._behavior_target.x() - current.x()
            delta_y = self._behavior_target.y() - current.y()
            self.update_flight_direction(delta_x, delta_y)
            easing = 1.0 - math.exp(-3.0 * dt)
            next_position = QPoint(
                round(current.x() + delta_x * easing),
                round(current.y() + delta_y * easing),
            )
            self.move(self.clamp_to_safe_area(next_position))
            if self.activity_mode == "sleeping" and abs(delta_x) <= 3 and abs(delta_y) <= 3:
                self.hide()
                self.animator.stop()
            self.update_flight_direction(delta_x, delta_y)
        if self._transition_kind:
            progress = min(1.0, (now - self._transition_started) / self._transition_duration)
            strength = 1 - progress if self._transition_kind == "entrance" else progress
            opacity = progress if self._transition_kind == "entrance" else 1 - progress
            if strength > 0.65 and int(now * 30) % 7 == 0:
                opacity *= 0.35
            self.setWindowOpacity(max(0.0, min(1.0, opacity)))
            if progress >= 1:
                was_exiting = self._transition_kind == "exit"
                self._transition_kind = None
                self.setWindowOpacity(1.0)
                if was_exiting:
                    QApplication.quit()
                    return
        if now >= self._next_blink:
            self._blink_until = now + 0.16
            self._next_blink = now + random.uniform(3.2, 7.0)
        if self.expression and now >= self.expression_until:
            self.expression = None
        if now >= self._click_fx_until:
            self._click_fx_kind = ""
        if self.state == "idle" and not self.music_singing and self.activity_mode == "idle":
            if self._random_dance_until and now >= self._random_dance_until:
                self._random_dance_until = 0.0
            if not self._random_dance_until and now >= self._next_random_dance:
                self._random_dance_until = now + random.uniform(3.0, 5.0)
                self._next_random_dance = self._random_dance_until + random.uniform(35, 75)
                self.react(random.choice(("happy", "excited", "wink")), 1.2)
            if self._idle_pose and now >= self._idle_pose_until:
                self.finish_idle_pose()
                self._next_idle_pose = now + random.uniform(24, 38)
            if (
                not self._idle_pose
                and not self._random_dance_until
                and self._drag_offset is None
                and not self.audio_connecting
                and not self.audio_ready
                and not self._transition_kind
                and not self._docked_corner
                and now >= self._next_idle_pose
            ):
                self._idle_pose = random.choice(("fly", "fly", "stand", "sit"))
                pose_duration = (
                    random.uniform(15.0, 21.0)
                    if self._idle_pose == "fly"
                    else random.uniform(3.0, 5.0)
                )
                self._idle_pose_until = now + pose_duration
                self._next_idle_pose = self._idle_pose_until
                if self._idle_pose == "fly":
                    self._flight_origin = self.pos()
                    self._flight_destination = self.choose_idle_flight_destination(self._flight_origin)
                    self._flight_started = now
                    self._flight_duration = self._idle_pose_until - now
                    self._flight_pattern = random.choice(FLIGHT_PATTERNS)
                if self._idle_pose == "stand":
                    self.react("excited", 1.0)
                elif self._idle_pose == "sit":
                    self.react("sleepy", 1.0)
                else:
                    self.react("curious", 1.0)
            if (
                self._idle_pose == "fly"
                and self._flight_origin is not None
                and self._flight_destination is not None
            ):
                progress = min(1.0, max(0.0, (now - self._flight_started) / self._flight_duration))
                envelope = math.sin(math.pi * progress)
                step_phase = math.tau * FLIGHT_CYCLES * progress
                # A slow eased journey carries Bee to a new rest point; each pattern adds
                # a gentle arc around the route while fading out cleanly at takeoff/landing.
                eased_progress = progress * progress * (3 - 2 * progress)
                start = self._flight_origin
                destination = self._flight_destination
                if self._flight_pattern == "figure_eight":
                    offset_x = math.sin(step_phase) * 34 * envelope
                    offset_y = math.sin(step_phase * 2) * 24 * envelope
                elif self._flight_pattern == "swoop":
                    offset_x = math.sin(step_phase) * 26 * envelope
                    offset_y = (-42 + math.sin(step_phase * 0.5) * 14) * envelope
                elif self._flight_pattern == "wander":
                    offset_x = (math.sin(step_phase) * 0.72 + math.sin(step_phase * 0.5) * 0.28) * 32 * envelope
                    offset_y = math.cos(step_phase * 1.5) * 24 * envelope
                else:
                    offset_x = math.cos(step_phase) * 30 * envelope
                    offset_y = math.sin(step_phase) * 22 * envelope
                flight_position = QPoint(
                    round(start.x() + (destination.x() - start.x()) * eased_progress + offset_x),
                    round(start.y() + (destination.y() - start.y()) * eased_progress + offset_y),
                )
                self.update_flight_direction(
                    flight_position.x() - self.x(),
                    flight_position.y() - self.y(),
                )
                self.move(self.clamp_to_safe_area(flight_position))
        # Gentle sound cues respect the existing voice and activity indicators.
        quiet_for_buzz = (
            self.state == "idle"
            and not self.audio_ready
            and not self.audio_connecting
            and not self.music_singing
            and self.chat.worker is None
            and (self.chat.voice_worker is None or not self.chat.voice_worker.isRunning())
            and (self.chat.speech_worker is None or not self.chat.speech_worker.isRunning())
        )
        if quiet_for_buzz and self.bee_settings.value("bee/buzzes", True, type=bool):
            if now >= self._next_buzz_at and self.buzz_effect is not None:
                self.buzz_effect.play()
                self._next_buzz_at = now + random.uniform(48.0, 105.0)
        if quiet_for_buzz and self.chat.voice_replies_enabled and self.bee_settings.value("bee/idle_chirps", True, type=bool):
            if now >= self._next_idle_chirp_at:
                mood_chirps = {
                    "charging": ("Bzz! Recharging my wings.", "Mmm, cozy charging time. Bzz."),
                    "busy": ("Bzz… focusing with you.", "Tiny focus buzz. You’ve got this."),
                    "low_battery": ("Bzz… let's find a charger soon.",),
                }
                if self.activity_mode == "coding":
                    chirps = ("Bzz… I’m keeping you company while you code.", "Tiny focus buzz. You’ve got this.")
                elif self.activity_mode == "playing":
                    chirps = ("Bzz! This is fun.", "A happy little buzz for your game.")
                elif self.activity_mode == "sleeping":
                    chirps = ("Bzz… nap time.",)
                else:
                    chirps = mood_chirps.get(self.device_mood, ("Buzz! Just checking in.", "Bzz bzz. I’m right here."))
                self.chat.start_speech_worker(self.chat.make_speech_worker(random.choice(chirps)))
                self._next_idle_chirp_at = now + random.uniform(150.0, 300.0)
        if self.state == "idle" and not self.expression and now >= self._next_idle_expression:
            self.idle_expression = random.choice(("happy", "curious", "sleepy", "surprised", "wink", "excited", "confused"))
            self._idle_expression_until = now + random.uniform(1.2, 2.4)
            self._next_idle_expression = now + random.uniform(10, 22)
        elif now >= self._idle_expression_until:
            self.idle_expression = "neutral"
        if now >= self._next_device_sample_at:
            self._next_device_sample_at = now + 3.0
            self.sample_laptop_status()
        self.update()

    def poll_hold_to_talk(self):
        if sys.platform != "win32" or self._quit_requested:
            return
        user32 = ctypes.windll.user32
        key_down = 0x8000
        control_down = bool(user32.GetAsyncKeyState(0x11) & key_down)
        alt_down = bool(user32.GetAsyncKeyState(0x12) & key_down)
        space_down = bool(user32.GetAsyncKeyState(0x20) & key_down)
        backspace_down = bool(user32.GetAsyncKeyState(0x08) & key_down)
        input_toggle_down = bool(user32.GetAsyncKeyState(0x49) & key_down)
        context_toggle_down = bool(user32.GetAsyncKeyState(0x4F) & key_down)
        pet_sleep_down = bool(user32.GetAsyncKeyState(0x42) & key_down)
        chord_down = control_down and alt_down and space_down
        stop_chord = control_down and alt_down and backspace_down
        input_toggle_chord = control_down and alt_down and input_toggle_down
        context_toggle_chord = control_down and alt_down and context_toggle_down
        pet_sleep_chord = control_down and alt_down and pet_sleep_down
        if pet_sleep_chord and not self._pet_sleep_hotkey_down:
            self.toggle_pet_sleep()
        self._pet_sleep_hotkey_down = pet_sleep_chord
        if input_toggle_chord and not self._click_through_hotkey_down:
            self.set_pet_click_through(not self._pet_click_through_user)
        self._click_through_hotkey_down = input_toggle_chord
        if context_toggle_chord and not self._context_hotkey_down:
            self.set_desktop_context_enabled(not self.desktop_context_enabled)
        self._context_hotkey_down = context_toggle_chord
        if stop_chord and not self._stop_hotkey_down:
            self.chat.stop_spoken_reply()
        self._stop_hotkey_down = stop_chord
        if chord_down and not self._hotkey_down:
            self._hotkey_down = True
            self.chat.start_hold_to_talk()
        elif not chord_down and self._hotkey_down:
            self._hotkey_down = False
            self.chat.stop_hold_to_talk()

    def paintEvent(self, _event):
        now = time.monotonic()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        if self._docked_corner:
            p.translate(52 if self._docked_corner.endswith("left") else 0, 52 if self._docked_corner.startswith("top") else 0)
            p.scale(0.5, 0.5)
        pulse = 0.5 + 0.5 * math.sin(self.phase)
        dancing = self.state == "idle" and (
            self.music_singing or now < self._random_dance_until
        )
        flying = self._idle_pose == "fly" or self._behavior_target is not None or self._dragging
        if flying:
            lift = 1.4 * math.sin(self.phase * 1.5)
            bank = self._flight_bank + 1.2 * math.sin(self.phase * 0.5)
            p.translate(52, 52 + lift)
            p.rotate(bank)
            p.translate(-52, -52)
        elif dancing:
            bounce = 1.8 * (0.5 - 0.5 * math.cos(self.phase * 2))
            sway = 3.0 * math.sin(self.phase)
            p.translate(52, 52 + bounce)
            p.rotate(sway)
            p.translate(-52, -52)
        elif self.state in {"listening", "thinking", "speaking"}:
            p.translate(0, math.sin(self.phase * 1.8) * 1.2)
        else:
            p.translate(0, math.sin(self.phase) * 1.4)

        p.setPen(Qt.PenStyle.NoPen)

        sprite_origin_x = 4
        sprite_origin_y = 4
        cell = BEE_PIXEL_SIZE
        wing_frame = (
            0
            if self.activity_mode == "sleeping"
            else round(math.sin(self.phase * BEE_WING_FLAP_SPEED) + 1.0)
        )
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        sprite_rect = QRectF(
            sprite_origin_x,
            sprite_origin_y,
            BEE_SPRITE_SIZE * cell,
            BEE_SPRITE_SIZE * cell,
        )
        turn_progress = min(1.0, max(0.0, (now - self._flight_turn_started) / 0.22))
        if turn_progress < 1.0 and self._flight_direction_from != self._flight_direction:
            p.setOpacity(1.0 - turn_progress)
            p.drawImage(sprite_rect, BEE_DIRECTION_IMAGES[(self._flight_direction_from, wing_frame)])
            p.setOpacity(turn_progress)
            p.drawImage(sprite_rect, BEE_DIRECTION_IMAGES[(self._flight_direction, wing_frame)])
            p.setOpacity(1.0)
        else:
            p.drawImage(sprite_rect, BEE_DIRECTION_IMAGES[(self._flight_direction, wing_frame)])

        mood = self.expression or (
            "singing" if self.music_singing and self.state == "idle"
            else self.device_mood if self.state == "idle" and self.device_mood in {"charging", "low_battery", "busy"}
            else self.idle_expression if self.state == "idle" and self.idle_expression != "neutral"
            else "neutral"
        )
        eye_color = QColor("#39291f")
        if self._flight_direction == "left":
            eye_centers = ((BEE_SPRITE_PADDING + 4.5, BEE_SPRITE_PADDING + 7.5),)
        elif self._flight_direction == "right":
            eye_centers = ((BEE_SPRITE_PADDING + 11.5, BEE_SPRITE_PADDING + 7.5),)
        else:
            eye_centers = (
                (BEE_SPRITE_PADDING + 6.0, BEE_SPRITE_PADDING + 8.5),
                (BEE_SPRITE_PADDING + 10.0, BEE_SPRITE_PADDING + 8.5),
            )
        eye_positions = tuple(
            (
                sprite_origin_x + (eye_x - 0.5) * cell,
                sprite_origin_y + (eye_y - 0.5) * cell,
            )
            for eye_x, eye_y in eye_centers
        )
        gaze_x = round(self.gaze_x * 0.25)
        gaze_y = round(self.gaze_y * 0.18)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(eye_color)
        if now < self._blink_until or mood in {"wink", "sleepy", "low_battery"}:
            for eye_x, eye_y in (eye_positions[:1] if mood == "wink" else eye_positions):
                p.fillRect(QRectF(eye_x + gaze_x, eye_y + gaze_y + 1, 5, 2), eye_color)
        elif self.state == "thinking" or mood in {"curious", "confused"}:
            for eye_x, eye_y in eye_positions:
                p.fillRect(QRectF(eye_x + gaze_x + 1, eye_y + gaze_y, 4, 4), eye_color)
        else:
            for eye_x, eye_y in eye_positions:
                p.fillRect(QRectF(eye_x + gaze_x, eye_y + gaze_y, 4, 5), eye_color)

        mouth_color = QColor("#39291f")
        mouth_x_by_direction = {"left": 3.5, "front": 8.0, "right": 12.5}
        mouth_y_by_direction = {"left": 9.5, "front": 11.5, "right": 9.5}
        mouth_center_x = BEE_SPRITE_PADDING + mouth_x_by_direction[self._flight_direction]
        mouth_center_y = BEE_SPRITE_PADDING + mouth_y_by_direction[self._flight_direction]
        mouth_x = sprite_origin_x + (mouth_center_x - 0.5) * cell
        mouth_y = sprite_origin_y + (mouth_center_y - 0.5) * cell
        if self.state == "speaking" or self.music_singing and self.state == "idle":
            mouth_height = 3 + 4 * (0.5 + 0.5 * math.sin(self.phase * 7))
            p.fillRect(QRectF(mouth_x, mouth_y, 4, mouth_height), mouth_color)
        elif self.state == "listening":
            p.fillRect(QRectF(mouth_x, mouth_y, 4, 4), mouth_color)
        elif now < self.eating_until:
            chew_height = 3 + 4 * (0.5 + 0.5 * math.sin(self.phase * 12))
            p.fillRect(QRectF(mouth_x, mouth_y, 4, chew_height), mouth_color)
        elif mood in {"happy", "charging", "singing"}:
            p.fillRect(QRectF(mouth_x - 2, mouth_y, 8, 2), mouth_color)
            p.fillRect(QRectF(mouth_x, mouth_y + 2, 4, 2), mouth_color)
        elif mood in {"sad", "concerned", "low_battery"}:
            p.fillRect(QRectF(mouth_x - 2, mouth_y + 2, 8, 2), mouth_color)
        else:
            p.fillRect(QRectF(mouth_x, mouth_y, 4, 2), mouth_color)
        p.restore()

        ring_color = QColor("#d98266") if self.audio_ready else QColor("#f2c766") if self.state == "listening" else QColor("#e0a64b")
        if self.device_mood == "charging" and not self.audio_ready:
            ring_color = QColor("#f2c766")
        glow_color = QColor(ring_color)
        glow_color.setAlpha(80 + int(pulse * 100))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow_color)
        p.drawEllipse(QRectF(52 - 6 - pulse, 93 - 6 - pulse, 12 + pulse * 2, 12 + pulse * 2))
        p.setPen(QPen(ring_color, 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(48.5, 89.5, 7, 7))
        if self._transition_kind:
            progress = min(1.0, (time.monotonic() - self._transition_started) / self._transition_duration)
            strength = 1 - progress if self._transition_kind == "entrance" else progress
            glitch_tick = int(self.phase * 5)
            if glitch_tick % 4 != 0:
                for index in range(4):
                    if (glitch_tick + index * 3) % 5 < 2:
                        band_y = 13 + ((glitch_tick * 9 + index * 15) % 62)
                        band_x = int(math.sin(self.phase * 11 + index * 2.1) * 5 * strength)
                        color = QColor("#e0a64b")
                        color.setAlpha(int((55 + index * 10) * strength))
                        p.fillRect(QRectF(8 + band_x, band_y, 30 + index * 12, 1.5), color)
                        color.setAlpha(int(30 * strength))
                        p.fillRect(QRectF(64 - band_x, band_y + 2, 22, 1), color)
        if now < self._click_fx_until:
            remaining = (self._click_fx_until - now) / 0.72
            glow_alpha = int(150 * remaining)
            p.setPen(QPen(QColor(224, 166, 75, glow_alpha), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            if self._click_fx_kind == "wave":
                wave_width = int((1 - remaining) * 20) + 4
                p.drawArc(QRectF(52 - wave_width, 52 - wave_width, wave_width * 2, wave_width * 2), 35 * 16, 265 * 16)
            elif self._click_fx_kind == "heart":
                p.setFont(QFont("Segoe UI Symbol", 13, QFont.Weight.Bold))
                p.drawText(QRectF(37, 4 - int((1 - remaining) * 5), 30, 23), Qt.AlignmentFlag.AlignCenter, "♥")
            else:
                for x, y, direction in ((16, 36, 1), (87, 39, -1), (30, 82, 1)):
                    p.drawLine(x, y - 4, x, y + 4)
                    p.drawLine(x - 4, y, x + 4, y)
                    p.drawLine(x - 3 * direction, y - 3, x + 3 * direction, y + 3)

    def clear_click_expression(self):
        if time.monotonic() >= self.expression_until:
            self.expression = None
            self.update()

    def mousePressEvent(self, event):
        if self._transition_kind or self._quit_requested:
            event.ignore()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._flight_origin is not None:
            self.interrupt_idle_pose("surprised")
        if event.button() == Qt.MouseButton.RightButton:
            self.show_companion_tools(event.globalPosition().toPoint())
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            if self._position_animation is not None:
                self._position_animation.stop()
            self._drag_settling_start = None
            self._drag_settling_target = None
            self._drag_release_pointer = None
            self._press_global = event.globalPosition().toPoint()
            self._drag_offset = self._press_global - self.frameGeometry().topLeft()
            self._last_drag_global = self._press_global
            self._drag_target_position = self.pos()
            self._dragging = False
            event.accept()

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            self.drag_hover = True
            self.update()
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        event.ignore()

    def dragLeaveEvent(self, event):
        self.drag_hover = False
        self.update()
        event.accept()

    def dropEvent(self, event: QDropEvent):
        self.drag_hover = False
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.receive_dropped_files(paths)
            event.acceptProposedAction()
        else:
            event.ignore()
        self.update()

    def receive_dropped_files(self, paths):
        if self.chat.project_root is not None:
            added, rejected = self.chat.add_project_paths(paths)
            if added:
                self.eating_until = time.monotonic() + 1.3
                self.react("excited", 1.2)
                self.setToolTip(f"Bee added {added} file(s) to the selected project")
            elif rejected:
                QMessageBox.information(
                    self.chat,
                    "Files not added to project",
                    "Drop supported files from inside the selected project folder.",
                )
            return
        added = self.chat.add_attachment_paths(paths)
        if added:
            self.eating_until = time.monotonic() + 1.3
            self.react("excited", 1.2)
            self.setToolTip(f"Bee added {added} file(s) to chat attachments")
        else:
            QMessageBox.information(
                self.chat,
                "Unsupported files",
                "Drop TXT, Markdown, JSON, CSV, DB, SQLite, or SQLite3 files onto Bee.",
            )

    def show_companion_tools(self, position):
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background:#2b2b2b; color:#f5f6f8; border:1px solid #484848; padding:5px; } "
            "QMenu::item { padding:8px 22px; border-radius:5px; } "
            "QMenu::item:selected { background:#454545; }"
        )
        apply_pixel_ui(menu)
        menu.addAction("Open Bee Notes", self.open_notes)
        menu.addAction("Open Code + Agents", self.open_code_workspace)
        menu.addSeparator()
        menu.addAction("Open chat", self.open_chat)
        menu.addAction("Open control panel", self.open_dashboard)
        hive_action = menu.addAction("Show Bee hive dock")
        hive_action.setCheckable(True)
        hive_action.setChecked(self.hive_dock_enabled)
        hive_action.toggled.connect(self.set_hive_dock_enabled)
        context_action = menu.addAction("Local focus and idle awareness (Ctrl+Alt+O)")
        context_action.setCheckable(True)
        context_action.setChecked(self.desktop_context_enabled)
        context_action.toggled.connect(self.set_desktop_context_enabled)
        settings = QSettings("Ki", "KiDesktopAssistant")
        buzz_action = menu.addAction("Bee buzz sounds")
        buzz_action.setCheckable(True)
        buzz_action.setChecked(settings.value("bee/buzzes", True, type=bool))
        buzz_action.toggled.connect(lambda enabled: settings.setValue("bee/buzzes", enabled))
        chirp_action = menu.addAction("Bee idle voice")
        chirp_action.setCheckable(True)
        chirp_action.setChecked(settings.value("bee/idle_chirps", True, type=bool))
        chirp_action.toggled.connect(lambda enabled: settings.setValue("bee/idle_chirps", enabled))
        click_through_action = menu.addAction("Toggle bee click-through (Ctrl+Alt+I)")
        click_through_action.setCheckable(True)
        click_through_action.setChecked(self._pet_click_through_user)
        click_through_action.toggled.connect(self.set_pet_click_through)
        menu.addSeparator()
        git_menu = menu.addMenu("Git · read-only")
        git_menu.addAction("Repository status", lambda: self.show_git_report("status"))
        git_menu.addAction("Changed files and diff", lambda: self.show_git_report("diff"))
        git_menu.addAction("Recent commits", lambda: self.show_git_report("log"))
        menu.addSeparator()
        menu.addAction("Exit Bee", self.request_quit)
        menu.exec(position)

    def set_hive_dock_enabled(self, enabled):
        self.hive_dock_enabled = bool(enabled)
        QSettings("Ki", "KiDesktopAssistant").setValue(
            "hive_dock_enabled", self.hive_dock_enabled
        )
        if self.hive_dock:
            if self.hive_dock_enabled:
                self.update_hive_activity()
                self.hive_dock.show()
                self.hive_dock.raise_()
            else:
                self.hive_dock.hide()

    def set_desktop_context_enabled(self, enabled):
        self.desktop_context_enabled = bool(enabled)
        QSettings("Ki", "KiDesktopAssistant").setValue(
            "desktop_context_enabled", self.desktop_context_enabled
        )
        if self.desktop_context_enabled and sys.platform == "win32":
            self.context_timer.start()
            self.poll_desktop_context()
        else:
            self.context_timer.stop()
            self.expression = None
            self.update_desktop_mode("idle")

    def set_pet_click_through(self, enabled):
        self._pet_click_through_user = bool(enabled)
        self._pet_input_override = self._pet_click_through_user
        QSettings("Ki", "KiDesktopAssistant").setValue(
            "pet_click_through", self._pet_click_through_user
        )
        self.apply_pet_input_mode()

    def apply_pet_input_mode(self):
        transparent = (
            self._pet_input_override
            if self._pet_input_override is not None
            else self._pet_click_through_user
            or self.activity_mode in {"coding", "playing", "sleeping"}
        )
        if transparent == self._pet_click_through_active:
            return
        self._pet_click_through_active = transparent
        flags = self.windowFlags()
        if transparent:
            flags |= Qt.WindowType.WindowTransparentForInput
        else:
            flags &= ~Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)
        if self.isVisible():
            self.show()
            self.raise_()

    def show_git_report(self, report_type):
        folder = self.chat.project_root or APP_DIR
        dialog = GitToolsDialog(folder, report_type, self)
        apply_pixel_ui(dialog)
        dialog.exec()

    def mouseMoveEvent(self, event):
        local = event.position()
        self.gaze_x = max(-3.0, min(3.0, (local.x() - 52) * 0.12))
        self.gaze_y = max(-2.0, min(2.0, (local.y() - 50) * 0.08))
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            current = event.globalPosition().toPoint()
            if not self._dragging:
                distance = (current - self._press_global).manhattanLength()
                if distance < QApplication.startDragDistance():
                    self.update()
                    event.accept()
                    return
                self._dragging = True
                # A manual placement takes priority over focus-following until activity changes.
                self._user_placed = True
                self._behavior_target = None
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            if self._last_drag_global is not None:
                delta = current - self._last_drag_global
                self.update_flight_direction(delta.x(), delta.y())
                self.gaze_x = max(-3.0, min(3.0, self.gaze_x + delta.x() * 0.25))
                self.gaze_y = max(-2.0, min(2.0, self.gaze_y + delta.y() * 0.20))
            self._last_drag_global = current
            next_position = self.clamp_to_drag_area(
                current - self._drag_offset,
                QApplication.screenAt(current),
            )
            area_screen = QApplication.screenAt(current) or QApplication.primaryScreen()
            if self._docked_corner and area_screen is not None:
                area = area_screen.availableGeometry()
                fully_visible = (
                    next_position.x() >= area.left()
                    and next_position.y() >= area.top()
                    and next_position.x() + self.width() <= area.right() + 1
                    and next_position.y() + self.height() <= area.bottom() + 1
                )
                if fully_visible:
                    self._docked_corner = None
            self._drag_target_position = next_position
            self.raise_()
            self.update()
            event.accept()
            return
        self.update()
        super().mouseMoveEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_global = None
            self._drag_offset = None
            self._dragging = False
            self._drag_target_position = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.handle_face_double_click()
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._drag_offset is not None:
            release_pointer = event.globalPosition().toPoint()
            distance = (release_pointer - self._press_global).manhattanLength()
            was_dragging = self._dragging
            release_position = None
            if was_dragging:
                # Use the release event itself so a fast final hand movement is not lost.
                release_position = self.clamp_to_drag_area(
                    release_pointer - self._drag_offset,
                    QApplication.screenAt(release_pointer),
                )
            self._drag_offset = None
            self._press_global = None
            self._last_drag_global = None
            self._dragging = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            if not was_dragging and distance < QApplication.startDragDistance():
                self._drag_target_position = None
                self.react_to_tap()
            elif was_dragging:
                self._user_placed = True
                self._drag_settling_start = self.pos()
                self._drag_settling_target = release_position or self._drag_target_position or self.pos()
                self._drag_settling_started = time.monotonic()
                self._drag_release_pointer = release_pointer
                self._drag_target_position = None
            event.accept()
