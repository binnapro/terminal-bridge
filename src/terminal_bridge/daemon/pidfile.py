"""PID file management."""

from __future__ import annotations

import os
import signal
from pathlib import Path

PIDFILE = Path("~/.config/terminal-bridge/bridge.pid").expanduser()


def write_pid() -> None:
    PIDFILE.parent.mkdir(parents=True, exist_ok=True)
    PIDFILE.write_text(str(os.getpid()))


def read_pid() -> int | None:
    if PIDFILE.exists():
        try:
            return int(PIDFILE.read_text().strip())
        except ValueError:
            return None
    return None


def remove_pid() -> None:
    PIDFILE.unlink(missing_ok=True)


def is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def send_signal(pid: int, sig: signal.Signals) -> None:
    os.kill(pid, sig)
