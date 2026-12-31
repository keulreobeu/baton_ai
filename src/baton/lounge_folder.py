"""Let the user pick a folder in the Windows folder window, in a process of its own.

The browser never tells a page the real path of a folder, so the lounge server asks for it here.
Run as a script, this file shows the window once and prints ``{"path": ...}``; a closed window is null.
"""
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

_open = threading.Lock()


def pick_folder(start: str, stopping=lambda: False) -> str | None:
    """The chosen folder, or None when the window was closed. The window ends with the lounge."""
    from .lounge_setup import SetupError, child_python
    if os.name != "nt":
        raise SetupError("folder_window_unavailable", 501)
    if not _open.acquire(blocking=False):
        raise SetupError("folder_window_open", 409)
    try:
        try:
            window = subprocess.Popen([child_python(), "-X", "utf8", "-P", __file__, start], stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=str(Path.home()),
                                      creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError:
            raise SetupError("folder_window_unavailable", 501) from None
        return _answer(window, stopping)
    finally:
        _open.release()


def _answer(window, stopping) -> str | None:
    from .lounge_setup import SetupError
    while True:
        try:
            output, _ = window.communicate(timeout=0.2)
            break
        except subprocess.TimeoutExpired:
            if stopping():
                window.kill()
                window.communicate()
                raise SetupError("lounge_stopping", 503) from None
    try:
        path = json.loads(output)["path"] if window.returncode == 0 else 0
    except (ValueError, KeyError, TypeError):
        path = 0
    if path is not None and not isinstance(path, str):
        raise SetupError("folder_window_unavailable", 501)
    return path


def main(argv) -> int:
    import tkinter
    from tkinter import filedialog
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # without it Windows scales the window up and it blurs
    except (AttributeError, OSError):
        pass
    owner = tkinter.Tk()
    # A window opened by a background server would stay behind the browser. An invisible owner that
    # is always on top, in the middle of the screen, brings the folder window to the front with it.
    owner.title("BATON 라운지")
    owner.attributes("-alpha", 0.0, "-topmost", True)
    owner.geometry(f"1x1+{owner.winfo_screenwidth() // 3}+{owner.winfo_screenheight() // 4}")
    owner.update()
    owner.focus_force()
    chosen = filedialog.askdirectory(parent=owner, initialdir=argv[0] if argv else None, mustexist=True,
                                     title="프로젝트 폴더 선택")
    owner.destroy()
    print(json.dumps({"path": os.path.normpath(chosen) if chosen else None}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
