"""WeChat frontend adapter (experimental) — itchat-uos bridge."""

from __future__ import annotations

import asyncio
import logging

from terminal_bridge.config import WechatConfig
from terminal_bridge.core.session_manager import SessionManager
from terminal_bridge.frontends.base import FrontendAdapter

log = logging.getLogger(__name__)


class WechatAdapter(FrontendAdapter):
    """WeChat adapter using itchat-uos. Experimental."""

    def __init__(
        self, session_manager: SessionManager, wechat_config: WechatConfig
    ) -> None:
        super().__init__(session_manager)
        self.wechat_config = wechat_config
        self._itchat = None
        self._session_id = "wechat-self"

    async def start(self) -> None:
        try:
            import itchat
        except ImportError:
            log.error("itchat-uos not installed. Run: pip install terminal-bridge[wechat]")
            return

        self._itchat = itchat

        def _on_text(msg):
            text = msg.get("Text", "")
            if not text:
                return
            loop = asyncio.get_event_loop()
            asyncio.run_coroutine_threadsafe(self._handle_input(text), loop)

        itchat.msg_register(itchat.content.TEXT)(lambda msg: _on_text(msg))

        # Run itchat in a thread (it's synchronous)
        await asyncio.to_thread(
            itchat.auto_login, hotReload=True, enableCmdQR=2
        )
        asyncio.create_task(asyncio.to_thread(itchat.run, block=True))
        log.info("WeChat adapter started (experimental)")

    async def stop(self) -> None:
        if self._itchat:
            await asyncio.to_thread(self._itchat.logout)
            log.info("WeChat adapter stopped")

    async def _handle_input(self, text: str) -> None:
        if not self.session_manager.has_session(self._session_id):
            await self.session_manager.create_session(self._session_id)
        await self.session_manager.send_input(self._session_id, text)

    async def send_output(self, session_id: str, text: str) -> None:
        if session_id != self._session_id or not self._itchat:
            return
        # Send to file helper (self) in WeChat
        await asyncio.to_thread(
            self._itchat.send, text, toUserName="filehelper"
        )
