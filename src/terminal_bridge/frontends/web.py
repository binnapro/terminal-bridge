"""Web frontend adapter — FastAPI + WebSocket."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

from terminal_bridge.config import WebConfig
from terminal_bridge.core.session_manager import SessionManager
from terminal_bridge.frontends.base import FrontendAdapter

log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent.parent.parent.parent / "static"


class WebAdapter(FrontendAdapter):
    """FastAPI + WebSocket real-time terminal bridge."""

    def __init__(self, session_manager: SessionManager, web_config: WebConfig) -> None:
        super().__init__(session_manager)
        self.web_config = web_config
        self._app = FastAPI(title="Terminal Bridge")
        self._server: uvicorn.Server | None = None
        self._connections: dict[str, list[WebSocket]] = {}  # session_id -> websockets
        self._setup_routes()

    def _setup_routes(self) -> None:
        app = self._app

        @app.get("/", response_class=HTMLResponse)
        async def index():
            html_path = STATIC_DIR / "index.html"
            if html_path.exists():
                return html_path.read_text()
            return "<h1>Terminal Bridge</h1><p>static/index.html not found</p>"

        @app.websocket("/ws/{session_id}")
        async def websocket_endpoint(ws: WebSocket, session_id: str):
            await ws.accept()
            log.info("WebSocket connected: %s", session_id)

            # Track connection
            if session_id not in self._connections:
                self._connections[session_id] = []
            self._connections[session_id].append(ws)

            # Auto-create session
            if not self.session_manager.has_session(session_id):
                await self.session_manager.create_session(session_id)
                await ws.send_json({"type": "system", "text": f"Session created: {session_id}"})

            try:
                while True:
                    data = await ws.receive_json()
                    if data.get("type") == "input":
                        text = data.get("text", "")
                        if text:
                            await self.session_manager.send_input(session_id, text)
                    elif data.get("type") == "stop":
                        await self.session_manager.destroy_session(session_id)
                        await ws.send_json({"type": "system", "text": "Session stopped."})
                        break
            except WebSocketDisconnect:
                log.info("WebSocket disconnected: %s", session_id)
            finally:
                if session_id in self._connections:
                    self._connections[session_id] = [
                        c for c in self._connections[session_id] if c != ws
                    ]

    async def start(self) -> None:
        config = uvicorn.Config(
            app=self._app,
            host=self.web_config.host,
            port=self.web_config.port,
            log_level="info",
        )
        self._server = uvicorn.Server(config)
        asyncio.create_task(self._server.serve())
        log.info("Web adapter started on %s:%d", self.web_config.host, self.web_config.port)

    async def stop(self) -> None:
        if self._server:
            self._server.should_exit = True
            log.info("Web adapter stopped")

    async def send_output(self, session_id: str, text: str) -> None:
        conns = self._connections.get(session_id, [])
        dead = []
        for ws in conns:
            try:
                await ws.send_json({"type": "output", "text": text})
            except Exception:
                dead.append(ws)
        for ws in dead:
            conns.remove(ws)
