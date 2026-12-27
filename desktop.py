"""Windows restart signal scoped to this login session, profile and installation."""
import _winapi as win
import hashlib
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
EVENT_MODIFY_STATE = 0x0002
EXIT_TIMEOUT_MS = 15000
POLL_SECONDS = .1


def sync_shortcut(logo):
    """Only update this install's existing shortcut on explicit desktop action."""
    if logo not in tuple("ABCDEF"):
        raise ValueError("无效图标")
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                        "-File", str(ROOT/"scripts/shortcut.ps1"), "-Logo", logo],
                       check=True, timeout=10, capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        raise ValueError("无法同步。请检查桌面众弈快捷方式是否指向本项目、图标是否已生成。") from None


def command():
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, str(ROOT / "main.py")]


def event_name(folder):
    # python.exe and pythonw.exe launch the same source installation.
    installation = sys.executable if getattr(sys, "frozen", False) else ROOT
    identity = "\0".join(os.path.normcase(os.path.abspath(p)) for p in (folder, installation))
    return "Local\\TableChorus.Restart." + hashlib.sha256(identity.encode()).hexdigest()


def request_restart(folder):
    try:
        handle = win.OpenEventW(EVENT_MODIFY_STATE, False, event_name(folder))
    except FileNotFoundError:
        return False
    if handle is None:
        return False
    try:
        win.SetEvent(handle)
        return True
    finally:
        win.CloseHandle(handle)


class Restart:
    def __init__(self, folder):
        self.handle = win.CreateEventW(0, True, False, event_name(folder))
        self.requested = False

    def signal(self):
        win.SetEvent(self.handle)

    def watch(self, window, stop):
        while not stop.wait(POLL_SECONDS):
            if win.WaitForSingleObject(self.handle, 0) == win.WAIT_OBJECT_0:
                self.requested = True
                window.destroy()
                return

    def close(self):
        win.CloseHandle(self.handle)


def wait_for_exit(pid):
    try:
        handle = win.OpenProcess(win.SYNCHRONIZE, False, pid)
    except OSError as exc:
        if exc.winerror == 87:  # The previous process already exited.
            return
        raise
    try:
        if win.WaitForSingleObject(handle, EXIT_TIMEOUT_MS) != win.WAIT_OBJECT_0:
            raise TimeoutError("原窗口未能正常退出，已取消重启")
    finally:
        win.CloseHandle(handle)


def relaunch():
    args = command()
    env = os.environ.copy()
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen([*args, "--wait-for", str(os.getpid())], cwd=Path(args[-1]).parent,
                     env=env, close_fds=True)
