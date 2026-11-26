"""Desktop application startup and operating-system integration."""

from __future__ import annotations

from .shared import *
from .chat import ChatWindow
from .dashboard import *
from .panel import CompanionWindow
from .robot import RobotWidget
from .startup import BeeBootWindow, BeeStartupController
from PySide6.QtNetwork import QLocalServer, QLocalSocket

_KI_INSTANCE_MUTEX = None
_KI_TOGGLE_EVENT = None
_KI_MUTEX_NAME = "Local\\KiDesktopAssistant"
_KI_TOGGLE_EVENT_NAME = "Local\\KiDesktopAssistantToggle"
_LINUX_CONTROL_SERVER_NAME = "BeeCompanionControl"


def _send_linux_control_command(command):
    """Send a one-shot action to the running Bee process over a local socket."""
    socket = QLocalSocket()
    socket.connectToServer(_LINUX_CONTROL_SERVER_NAME)
    if not socket.waitForConnected(350):
        return False
    socket.write(command.encode("ascii"))
    socket.flush()
    if not socket.waitForBytesWritten(350):
        socket.disconnectFromServer()
        return False
    received_reply = socket.waitForReadyRead(700)
    reply = bytes(socket.readAll()) if received_reply else b""
    socket.disconnectFromServer()
    return reply == b"ok"


class BeeShortcutEventFilter(QObject):
    """Handle focused-app shortcuts and prevent polled hotkeys entering text fields."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.robot = None

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            modifiers = event.modifiers()
            chord = modifiers & Qt.KeyboardModifier.ControlModifier and modifiers & Qt.KeyboardModifier.AltModifier
            if (
                sys.platform == "win32"
                and chord
                and event.key() in (Qt.Key.Key_K, Qt.Key.Key_B)
            ):
                # The global listener handles background use; keep an in-app close fallback.
                if (
                    event.type() == QEvent.Type.KeyPress
                    and event.key() == Qt.Key.Key_K
                    and self.robot is not None
                ):
                    self.robot.handle_launch_hotkey()
                return True
            if chord and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Backspace):
                return True
        return super().eventFilter(watched, event)

def main():
    global _KI_INSTANCE_MUTEX, _KI_TOGGLE_EVENT
    kernel32 = None
    # Named kernel events provide Windows single-instance behavior; other desktop systems use the shared Qt startup path.
    if sys.platform == "win32":
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
        kernel32.CreateEventW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.OpenEventW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
        kernel32.OpenEventW.restype = ctypes.c_void_p
        kernel32.SetEvent.argtypes = (ctypes.c_void_p,)
        kernel32.SetEvent.restype = wintypes.BOOL
        kernel32.WaitForSingleObject.argtypes = (ctypes.c_void_p, wintypes.DWORD)
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
        kernel32.CloseHandle.restype = wintypes.BOOL
        _KI_TOGGLE_EVENT = kernel32.CreateEventW(None, False, False, _KI_TOGGLE_EVENT_NAME)
        _KI_INSTANCE_MUTEX = kernel32.CreateMutexW(None, False, _KI_MUTEX_NAME)
        if kernel32.GetLastError() == 183:
            # A second Bee.vbs launch asks the running desktop app to close.
            event_handle = kernel32.OpenEventW(0x0002, False, _KI_TOGGLE_EVENT_NAME)
            if event_handle:
                kernel32.SetEvent(event_handle)
                kernel32.CloseHandle(event_handle)
            return
    control_server = None
    if sys.platform != "win32":
        command = next(
            (argument for argument in sys.argv[1:] if argument in {"--toggle-app", "--toggle-bee"}),
            "show_app",
        )
        control_action = {"--toggle-app": "toggle_app", "--toggle-bee": "toggle_bee"}.get(command, command)
        app = QApplication([sys.argv[0]])
        app.setApplicationName("Bee&Tot")
        apply_honey_theme(app)
        if _send_linux_control_command(control_action):
            return
    else:
        app = QApplication(sys.argv)
        app.setApplicationName("Bee&Tot")
        apply_honey_theme(app)
    app.setQuitOnLastWindowClosed(False)
    if sys.platform != "win32":
        control_server = QLocalServer(app)
        if not control_server.listen(_LINUX_CONTROL_SERVER_NAME):
            # Remove only a stale socket left by a crashed Bee process.
            if not _send_linux_control_command(control_action):
                QLocalServer.removeServer(_LINUX_CONTROL_SERVER_NAME)
                if not control_server.listen(_LINUX_CONTROL_SERVER_NAME):
                    raise RuntimeError("Bee could not create its local Linux shortcut listener.")
    if kernel32 is not None and _KI_TOGGLE_EVENT:
        toggle_timer = QTimer(app)
        def check_toggle_request():
            if kernel32.WaitForSingleObject(_KI_TOGGLE_EVENT, 0) == 0:
                robot.handle_launch_hotkey()
        toggle_timer.timeout.connect(check_toggle_request)
        toggle_timer.start(100)
    shortcut_filter = BeeShortcutEventFilter(app)
    app.installEventFilter(shortcut_filter)
    robot = RobotWidget()
    shortcut_filter.robot = robot
    if control_server is not None:
        def process_control_message(connection):
            command_text = bytes(connection.readAll()).decode("ascii", errors="ignore").strip()
            connection.write(b"ok")
            connection.flush()
            if command_text == "toggle_app":
                QTimer.singleShot(0, robot.handle_launch_hotkey)
            elif command_text == "toggle_bee":
                QTimer.singleShot(0, robot.toggle_pet_sleep)
            elif command_text == "show_app":
                def show_bee():
                    if robot._pet_sleeping:
                        robot.toggle_pet_sleep()
                    robot.open_chat()
                QTimer.singleShot(0, show_bee)
            connection.disconnectFromServer()

        def accept_control_connections():
            while control_server.hasPendingConnections():
                connection = control_server.nextPendingConnection()
                connection.readyRead.connect(lambda socket=connection: process_control_message(socket))
                if connection.bytesAvailable():
                    process_control_message(connection)

        control_server.newConnection.connect(accept_control_connections)
    splash = BeeBootWindow()
    startup = BeeStartupController(robot, splash, app)
    app.aboutToQuit.connect(robot.agent_monitor.close_server)
    app.aboutToQuit.connect(robot.phone_bridge.stop)
    splash.show()
    startup.start()
    exit_code = app.exec()
    if kernel32 is not None:
        if _KI_TOGGLE_EVENT:
            kernel32.CloseHandle(_KI_TOGGLE_EVENT)
            _KI_TOGGLE_EVENT = None
        if _KI_INSTANCE_MUTEX:
            kernel32.CloseHandle(_KI_INSTANCE_MUTEX)
            _KI_INSTANCE_MUTEX = None
    sys.exit(exit_code)
