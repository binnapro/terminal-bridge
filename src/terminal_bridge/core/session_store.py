"""Persistent user → ClaudeSession mapping."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from terminal_bridge.core.claude_session import ClaudeSession

log = logging.getLogger(__name__)

DEFAULT_PATH = Path("~/.config/terminal-bridge/sessions.json").expanduser()


class SessionStore:
    """Manages the user_key → ClaudeSession mapping with file persistence."""

    def __init__(self, path: Path | None = None, ttl_days: int = 7) -> None:
        self.path = path or DEFAULT_PATH
        self.ttl_days = ttl_days
        self._sessions: dict[str, ClaudeSession] = {}
        self.load()

    def get_or_create(
        self,
        user_key: str,
        cwd: str,
        *,
        permission_mode: str = "auto",
        model: str = "",
        extra_args: list[str] | None = None,
    ) -> ClaudeSession:
        """Return an existing valid session or create a new one."""
        session = self._sessions.get(user_key)
        if session and not session.is_expired(self.ttl_days):
            return session

        if session:
            log.info("Session expired for %s, creating new one", user_key)

        session = ClaudeSession.new(
            cwd=cwd,
            permission_mode=permission_mode,
            model=model,
            extra_args=extra_args or [],
        )
        self._sessions[user_key] = session
        self.save()
        log.info("Created session %s for user %s", session.session_id, user_key)
        return session

    def reset(
        self,
        user_key: str,
        cwd: str,
        *,
        permission_mode: str = "auto",
        model: str = "",
        extra_args: list[str] | None = None,
    ) -> ClaudeSession:
        """Force-create a new session (e.g. /new command)."""
        session = ClaudeSession.new(
            cwd=cwd,
            permission_mode=permission_mode,
            model=model,
            extra_args=extra_args or [],
        )
        self._sessions[user_key] = session
        self.save()
        log.info("Reset session for user %s → %s", user_key, session.session_id)
        return session

    def get(self, user_key: str) -> ClaudeSession | None:
        return self._sessions.get(user_key)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {k: v.to_dict() for k, v in self._sessions.items()}
        self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False))

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text())
            self._sessions = {
                k: ClaudeSession.from_dict(v) for k, v in raw.items()
            }
            log.info("Loaded %d sessions from %s", len(self._sessions), self.path)
        except (json.JSONDecodeError, KeyError, TypeError):
            log.warning("Failed to load sessions from %s, starting fresh", self.path)
            self._sessions = {}
