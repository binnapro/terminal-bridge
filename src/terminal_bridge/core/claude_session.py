"""Claude subprocess session — calls `claude -p` for each message."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

log = logging.getLogger(__name__)


@dataclass
class ClaudeResult:
    """Parsed result from a `claude -p` invocation."""

    text: str
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    total_cost_usd: float = 0.0
    session_id: str = ""
    num_turns: int = 0


@dataclass
class ClaudeSession:
    """Wraps a Claude Code session accessed via `claude -p`."""

    session_id: str
    cwd: str
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    _first_call: bool = field(default=True, init=False, repr=False)

    # Configurable
    permission_mode: str = "auto"
    model: str = ""
    extra_args: list[str] = field(default_factory=list)

    @staticmethod
    def new(cwd: str, **kwargs) -> ClaudeSession:
        """Create a new session with a random UUID."""
        return ClaudeSession(
            session_id=str(uuid.uuid4()),
            cwd=cwd,
            **kwargs,
        )

    def is_expired(self, days: int = 7) -> bool:
        elapsed = datetime.now(timezone.utc) - self.created_at
        return elapsed.days >= days

    def _build_cmd(self, message: str) -> list[str]:
        cmd = ["claude", "-p", "--output-format", "json"]

        if self._first_call:
            cmd += ["--session-id", self.session_id]
        else:
            cmd += ["--resume", self.session_id]

        if self.permission_mode:
            cmd += ["--permission-mode", self.permission_mode]

        if self.model:
            cmd += ["--model", self.model]

        cmd += self.extra_args
        cmd.append(message)
        return cmd

    async def send(self, message: str) -> ClaudeResult:
        """Call `claude -p` and return the parsed result."""
        cmd = self._build_cmd(message)
        log.info("ClaudeSession.send: %s (cwd=%s, first=%s)", cmd[:6], self.cwd, self._first_call)

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=self.cwd,
        )
        stdout, stderr = await proc.communicate()

        if proc.returncode != 0:
            err = stderr.decode(errors="replace").strip()
            log.error("claude -p exited %d: %s", proc.returncode, err)
            return ClaudeResult(
                text=f"Error (exit {proc.returncode}): {err}",
                session_id=self.session_id,
            )

        self._first_call = False
        return self._parse(stdout.decode(errors="replace"))

    def _parse(self, raw: str) -> ClaudeResult:
        """Parse the JSON output from `claude -p --output-format json`."""
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            log.warning("Failed to parse claude JSON, returning raw text")
            return ClaudeResult(text=raw.strip(), session_id=self.session_id)

        result_text = data.get("result", raw.strip())

        # Extract usage info
        model = ""
        input_tokens = 0
        output_tokens = 0
        num_turns = data.get("num_turns", 0)
        total_cost = data.get("cost_usd", 0.0) or data.get("total_cost_usd", 0.0)

        # Model usage is nested (camelCase keys from claude -p)
        model_usage = data.get("modelUsage", {})
        if model_usage:
            for m, usage in model_usage.items():
                model = m
                input_tokens = usage.get("inputTokens", 0)
                output_tokens = usage.get("outputTokens", 0)
                break

        # Fallback: session_id from response
        sid = data.get("session_id", self.session_id)

        return ClaudeResult(
            text=result_text,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_cost_usd=total_cost,
            session_id=sid,
            num_turns=num_turns,
        )

    def to_dict(self) -> dict:
        """Serialize for persistence."""
        return {
            "session_id": self.session_id,
            "cwd": self.cwd,
            "created_at": self.created_at.isoformat(),
            "permission_mode": self.permission_mode,
            "model": self.model,
            "extra_args": self.extra_args,
        }

    @classmethod
    def from_dict(cls, d: dict) -> ClaudeSession:
        """Deserialize from persisted dict."""
        session = cls(
            session_id=d["session_id"],
            cwd=d["cwd"],
            created_at=datetime.fromisoformat(d["created_at"]),
            permission_mode=d.get("permission_mode", "auto"),
            model=d.get("model", ""),
            extra_args=d.get("extra_args", []),
        )
        session._first_call = False  # restored session has been used before
        return session
