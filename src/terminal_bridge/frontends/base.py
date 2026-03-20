"""Base class for frontend adapters."""

from __future__ import annotations

import abc

from terminal_bridge.core.session_manager import SessionManager


class FrontendAdapter(abc.ABC):
    """Interface that all frontend adapters implement."""

    def __init__(self, session_manager: SessionManager) -> None:
        self.session_manager = session_manager

    @abc.abstractmethod
    async def start(self) -> None:
        """Start the frontend (non-blocking)."""

    @abc.abstractmethod
    async def stop(self) -> None:
        """Gracefully shut down."""

    async def send_output(self, session_id: str, text: str) -> None:
        """Send terminal output back to the user.

        Optional — only needed by push-mode frontends (Web/WebSocket).
        Subprocess-mode frontends (Telegram) use request-response instead.
        """
