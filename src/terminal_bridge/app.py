"""Main application — orchestrates session manager and frontend adapters."""

from __future__ import annotations

import asyncio
import logging
import signal

from terminal_bridge.config import AppConfig, load_config
from terminal_bridge.core.session_manager import SessionManager
from terminal_bridge.frontends.base import FrontendAdapter

log = logging.getLogger(__name__)


class App:
    """Top-level application that wires everything together."""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or load_config()
        self._frontends: list[FrontendAdapter] = []
        self._session_manager: SessionManager | None = None
        self._shutdown_event = asyncio.Event()

    async def _output_callback(self, session_id: str, text: str) -> None:
        """Dispatch tmux output to push-mode frontends (Web)."""
        for frontend in self._frontends:
            try:
                await frontend.send_output(session_id, text)
            except Exception:
                log.exception("Error sending output via %s", type(frontend).__name__)

    def _build_frontends(self) -> None:
        assert self._session_manager is not None

        if self.config.telegram.enabled:
            from terminal_bridge.frontends.telegram import TelegramAdapter
            self._frontends.append(
                TelegramAdapter(self._session_manager, self.config.telegram)
            )

        if self.config.web.enabled:
            from terminal_bridge.frontends.web import WebAdapter
            self._frontends.append(
                WebAdapter(self._session_manager, self.config.web)
            )

        if self.config.wechat.enabled:
            try:
                from terminal_bridge.frontends.wechat import WechatAdapter
                self._frontends.append(
                    WechatAdapter(self._session_manager, self.config.wechat)
                )
            except ImportError:
                log.warning("WeChat adapter requires itchat-uos: pip install terminal-bridge[wechat]")

    async def start(self) -> None:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        )

        self._session_manager = SessionManager(
            config=self.config, output_callback=self._output_callback
        )
        self._build_frontends()

        for fe in self._frontends:
            await fe.start()
            log.info("Started frontend: %s", type(fe).__name__)

        log.info("Terminal Bridge running. Press Ctrl+C to stop.")

        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, self._shutdown_event.set)

        await self._shutdown_event.wait()
        await self.stop()

    async def stop(self) -> None:
        log.info("Shutting down...")
        for fe in self._frontends:
            try:
                await fe.stop()
            except Exception:
                log.exception("Error stopping %s", type(fe).__name__)

        if self._session_manager:
            await self._session_manager.destroy_all()

        log.info("Terminal Bridge stopped.")


def run(config: AppConfig | None = None) -> None:
    app = App(config)
    asyncio.run(app.start())
