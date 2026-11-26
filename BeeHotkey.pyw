"""Register Bee's Windows system hotkey while Bee itself is closed."""
from __future__ import annotations
import ctypes
import os
import subprocess
from pathlib import Path
from ctypes import wintypes

if os.name != "nt":
    raise SystemExit(0)

PROJECT_DIR = Path(__file__).resolve().parent
BEE_SCRIPT = PROJECT_DIR / "Bee.vbs"
HOTKEY_ID, WM_HOTKEY = 0xBEE, 0x0312
MOD_CONTROL, MOD_ALT, MOD_NOREPEAT = 0x0002, 0x0001, 0x4000
VK_K = 0x4B
MUTEX_NAME = "Local\\BeeCompanionHotkeyListener"

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
user32.GetMessageW.restype = ctypes.c_int
kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
kernel32.CreateMutexW.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
kernel32.CloseHandle.restype = wintypes.BOOL


def write_status(message: str) -> None:
    """Record registration results locally to make keyboard conflicts diagnosable."""
    status_path = Path(os.environ.get("LOCALAPPDATA", str(PROJECT_DIR))) / "Bee_Companion" / "hotkey_status.txt"
    try:
        status_path.parent.mkdir(parents=True, exist_ok=True)
        status_path.write_text(message + "\n", encoding="utf-8")
    except OSError:
        pass


def main() -> None:
    mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not mutex:
        write_status(f"Could not create Bee hotkey listener lock (Windows error {ctypes.get_last_error()}).")
        return
    if ctypes.get_last_error() == 183:
        kernel32.CloseHandle(mutex)
        return

    registered = False
    try:
        if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_K):
            write_status(f"Ctrl+Alt+K registration failed (Windows error {ctypes.get_last_error()}).")
            return
        registered = True
        write_status("Ready: Ctrl+Alt+K starts Bee or closes the running app.")
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY and message.wParam == HOTKEY_ID:
                try:
                    wscript = Path(os.environ["SystemRoot"]) / "System32" / "wscript.exe"
                    subprocess.Popen(
                        [str(wscript), str(BEE_SCRIPT)],
                        cwd=str(PROJECT_DIR),
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                except OSError as error:
                    write_status(f"Could not start Bee.vbs: {error}")
    finally:
        if registered:
            user32.UnregisterHotKey(None, HOTKEY_ID)
        kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    main()
