"""Output change detector — polls tmux capture-pane and fires callbacks on new output."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any

from terminal_bridge.core.tmux import TmuxSession

log = logging.getLogger(__name__)

OutputCallback = Callable[[str, str], Coroutine[Any, Any, None]]
# callback(session_id: str, new_output: str)


@dataclass
class OutputDetector:
    """Polls a tmux session's pane and detects new output via diff."""

    session: TmuxSession
    session_id: str
    callback: OutputCallback
    poll_interval: float = 0.5
    debounce_timeout: float = 1.5

    _last_snapshot: str = field(default="", init=False)
    _pending_output: str = field(default="", init=False)
    _debounce_task: asyncio.Task | None = field(default=None, init=False)
    _running: bool = field(default=False, init=False)

    async def start(self) -> None:
        """Start the polling loop."""
        self._running = True
        # Take initial snapshot to avoid sending existing content
        self._last_snapshot = await self.session.capture_pane()
        asyncio.create_task(self._poll_loop())
        log.info("OutputDetector started for %s", self.session_id)

    async def stop(self) -> None:
        self._running = False
        if self._debounce_task and not self._debounce_task.done():
            self._debounce_task.cancel()

    def _extract_new_output(self, old: str, new: str) -> str:
        """Find new content by anchoring on the tail of old snapshot."""
        if not old.strip():
            return new.strip()

        old_lines = old.rstrip("\n").split("\n")
        new_lines = new.rstrip("\n").split("\n")

        # Use last few non-empty lines of old as anchor
        anchor_lines = [l for l in old_lines if l.strip()][-5:]
        if not anchor_lines:
            return new.strip()

        anchor = anchor_lines[0]

        # Find anchor in new content, searching from end
        for i in range(len(new_lines) - 1, -1, -1):
            if anchor in new_lines[i]:
                # Everything after the anchor block is new
                rest = new_lines[i + len(anchor_lines):]
                result = "\n".join(rest).strip()
                return result

        # Anchor not found — content scrolled past, return all new
        return new.strip()

    async def _poll_loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(self.poll_interval)
                current = await self.session.capture_pane()

                if current == self._last_snapshot:
                    continue

                new_output = self._extract_new_output(self._last_snapshot, current)
                log.debug(
                    "[%s] snapshot changed, extracted %d chars (snapshot %d→%d)",
                    self.session_id, len(new_output),
                    len(self._last_snapshot), len(current),
                )
                self._last_snapshot = current

                if not new_output:
                    log.debug("[%s] extract returned empty, falling back to last-screen diff", self.session_id)
                    # Fallback: send the visible screen portion as-is
                    # Take last 50 non-empty lines as "current screen"
                    screen_lines = [l for l in current.rstrip("\n").split("\n") if l.strip()][-50:]
                    new_output = "\n".join(screen_lines).strip()
                    if not new_output:
                        continue

                # Accumulate pending output and reset debounce timer
                if self._pending_output:
                    self._pending_output += "\n" + new_output
                else:
                    self._pending_output = new_output

                if self._debounce_task and not self._debounce_task.done():
                    self._debounce_task.cancel()
                self._debounce_task = asyncio.create_task(self._debounce_fire())

            except asyncio.CancelledError:
                break
            except Exception:
                log.exception("OutputDetector poll error for %s", self.session_id)

    async def _debounce_fire(self) -> None:
        """Wait for debounce period then fire callback with accumulated output."""
        try:
            await asyncio.sleep(self.debounce_timeout)
            output = self._pending_output
            self._pending_output = ""
            if output:
                log.info("[%s] debounce fired, sending %d chars to callback", self.session_id, len(output))
                await self.callback(self.session_id, output)
        except asyncio.CancelledError:
            pass  # Timer reset — will fire again later
