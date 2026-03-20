"""macOS launchd service management."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

PLIST_NAME = "com.terminal-bridge.daemon.plist"
PLIST_DIR = Path("~/Library/LaunchAgents").expanduser()
PLIST_PATH = PLIST_DIR / PLIST_NAME


def _get_python() -> str:
    return sys.executable


def _plist_content() -> str:
    python = _get_python()
    return dedent(f"""\
        <?xml version="1.0" encoding="UTF-8"?>
        <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
          "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
        <plist version="1.0">
        <dict>
            <key>Label</key>
            <string>com.terminal-bridge.daemon</string>
            <key>ProgramArguments</key>
            <array>
                <string>{python}</string>
                <string>-m</string>
                <string>terminal_bridge</string>
            </array>
            <key>RunAtLoad</key>
            <true/>
            <key>KeepAlive</key>
            <true/>
            <key>StandardOutPath</key>
            <string>/tmp/terminal-bridge.stdout.log</string>
            <key>StandardErrorPath</key>
            <string>/tmp/terminal-bridge.stderr.log</string>
            <key>EnvironmentVariables</key>
            <dict>
                <key>PATH</key>
                <string>/usr/local/bin:/usr/bin:/bin:/opt/homebrew/bin</string>
            </dict>
        </dict>
        </plist>
    """)


def install_service() -> None:
    PLIST_DIR.mkdir(parents=True, exist_ok=True)
    PLIST_PATH.write_text(_plist_content())
    print(f"Installed: {PLIST_PATH}")


def uninstall_service() -> None:
    if PLIST_PATH.exists():
        subprocess.run(["launchctl", "unload", str(PLIST_PATH)], check=False)
        PLIST_PATH.unlink()
        print(f"Removed: {PLIST_PATH}")
    else:
        print("Service not installed.")
