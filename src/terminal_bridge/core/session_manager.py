"""Session manager — manages tmux sessions (Web) and Claude subprocess sessions (Telegram)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from terminal_bridge.config import AppConfig
from terminal_bridge.core.claude_session import ClaudeResult
from terminal_bridge.core.output_detector import OutputCallback, OutputDetector
from terminal_bridge.core.session_store import SessionStore
from terminal_bridge.core.tmux import TmuxSession

log = logging.getLogger(__name__)


@dataclass
class ManagedSession:
    tmux: TmuxSession
    detector: OutputDetector


@dataclass
class SessionManager:
    """Manages tmux sessions (push mode) and Claude subprocess sessions (request-response)."""

    config: AppConfig
    output_callback: OutputCallback | None = None
    _sessions: dict[str, ManagedSession] = field(default_factory=dict, init=False)
    _store: SessionStore | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self._store = SessionStore(ttl_days=self.config.session_ttl_days)

    # ── Claude subprocess mode (request-response) ──────────────────────

    async def send_message(self, user_key: str, text: str, *, cwd: str | None = None) -> ClaudeResult:
        """Send a message via `claude -p` and return the structured result."""
        cwd = cwd or str(Path(self.config.default_cwd).expanduser())
        cfg = self.config.claude

        session = self._store.get_or_create(
            user_key,
            cwd,
            permission_mode=cfg.permission_mode,
            model=cfg.model,
            extra_args=cfg.extra_args,
        )
        result = await session.send(text)
        self._store.save()
        return result

    def reset_session(self, user_key: str, cwd: str | None = None) -> None:
        """Force-create a new Claude session for a user (e.g. /new command)."""
        cwd = cwd or str(Path(self.config.default_cwd).expanduser())
        cfg = self.config.claude
        self._store.reset(
            user_key,
            cwd,
            permission_mode=cfg.permission_mode,
            model=cfg.model,
            extra_args=cfg.extra_args,
        )

    def get_session_info(self, user_key: str) -> dict | None:
        """Return session metadata for /status command."""
        session = self._store.get(user_key)
        if not session:
            return None
        return {
            "session_id": session.session_id,
            "cwd": session.cwd,
            "created_at": session.created_at.isoformat(),
            "expired": session.is_expired(self.config.session_ttl_days),
            "model": session.model,
            "permission_mode": session.permission_mode,
        }

    # ── Tmux push mode (Web adapter) ──────────────────────────────────

    async def create_session(
        self, session_id: str, *, cli: str | None = None
    ) -> ManagedSession:
        if session_id in self._sessions:
            return self._sessions[session_id]

        if not self.output_callback:
            raise RuntimeError("output_callback required for tmux sessions")

        cli = cli or self.config.default_cli
        name = f"{self.config.tmux.session_prefix}{session_id}"

        tmux = TmuxSession(name=name, shell_command=cli)
        await tmux.create()

        detector = OutputDetector(
            session=tmux,
            session_id=session_id,
            callback=self.output_callback,
            poll_interval=self.config.tmux.poll_interval,
            debounce_timeout=self.config.tmux.debounce_timeout,
        )
        await detector.start()

        managed = ManagedSession(tmux=tmux, detector=detector)
        self._sessions[session_id] = managed
        log.info("Created managed session: %s (cli=%s)", session_id, cli)
        return managed

    async def send_input(self, session_id: str, text: str) -> None:
        managed = self._sessions.get(session_id)
        if not managed:
            raise KeyError(f"Session {session_id} not found")
        await managed.tmux.send_keys(text)

    async def destroy_session(self, session_id: str) -> None:
        managed = self._sessions.pop(session_id, None)
        if managed:
            await managed.detector.stop()
            await managed.tmux.destroy()
            log.info("Destroyed managed session: %s", session_id)

    async def destroy_all(self) -> None:
        for sid in list(self._sessions):
            await self.destroy_session(sid)

    def has_session(self, session_id: str) -> bool:
        return session_id in self._sessions
