"""Tmux session management — async wrapper around tmux CLI."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from terminal_bridge.core.ansi import strip_ansi

log = logging.getLogger(__name__)


@dataclass
class TmuxSession:
    """Wraps a single tmux session."""

    name: str
    shell_command: str | None = None  # e.g. "claude" — what to launch inside

    async def _run(self, *args: str) -> str:
        proc = await asyncio.create_subprocess_exec(
            "tmux", *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            err = stderr.decode().strip()
            raise RuntimeError(f"tmux {' '.join(args)} failed: {err}")
        return stdout.decode()

    async def exists(self) -> bool:
        try:
            await self._run("has-session", "-t", self.name)
            return True
        except RuntimeError:
            return False

    async def create(self) -> None:
        if await self.exists():
            log.info("Session %s already exists", self.name)
            return
        cmd = ["new-session", "-d", "-s", self.name, "-x", "200", "-y", "50"]
        if self.shell_command:
            cmd.extend([self.shell_command])
        await self._run(*cmd)
        log.info("Created tmux session: %s", self.name)

    async def destroy(self) -> None:
        if await self.exists():
            await self._run("kill-session", "-t", self.name)
            log.info("Destroyed tmux session: %s", self.name)

    async def send_keys(self, text: str, *, enter: bool = True) -> None:
        args = ["send-keys", "-t", self.name, text]
        if enter:
            args.append("Enter")
        await self._run(*args)

    async def capture_pane(self, *, history: int = 2000) -> str:
        """Capture the pane buffer content."""
        raw = await self._run(
            "capture-pane", "-t", self.name, "-p",
            "-S", str(-history),
        )
        return strip_ansi(raw)
