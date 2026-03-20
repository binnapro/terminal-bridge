"""Telegram frontend adapter — subprocess mode via `claude -p`."""

from __future__ import annotations

import html
import logging
import re

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from terminal_bridge.config import TelegramConfig
from terminal_bridge.core.session_manager import SessionManager
from terminal_bridge.frontends.base import FrontendAdapter

log = logging.getLogger(__name__)

MAX_MSG_LEN = 4096  # Telegram message limit


def _split_message(text: str, limit: int = MAX_MSG_LEN) -> list[str]:
    """Split long text into chunks respecting the Telegram limit."""
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break
        cut = text.rfind("\n", 0, limit)
        if cut == -1:
            cut = limit
        chunks.append(text[:cut])
        text = text[cut:].lstrip("\n")
    return chunks


def _md_to_tg_html(text: str) -> str:
    """Convert markdown to Telegram-compatible HTML.

    Supports: code blocks, inline code, bold, italic, links.
    Escapes HTML entities in plain text to avoid parse errors.
    """
    parts: list[str] = []
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        # Fenced code block: ```lang ... ```
        if line.strip().startswith("```"):
            lang = line.strip()[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip closing ```
            code = html.escape("\n".join(code_lines))
            if lang:
                parts.append(f'<pre><code class="language-{html.escape(lang)}">{code}</code></pre>')
            else:
                parts.append(f"<pre>{code}</pre>")
            continue
        # Normal line — process inline formatting
        parts.append(_inline_format(line))
        i += 1
    return "\n".join(parts)


def _inline_format(line: str) -> str:
    """Process inline markdown: `code`, **bold**, *italic*, [text](url)."""
    # First escape HTML in the whole line
    line = html.escape(line)
    # Inline code: `...` (must be before bold/italic to avoid conflicts)
    line = re.sub(r'`([^`]+)`', r'<code>\1</code>', line)
    # Bold: **...**
    line = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', line)
    # Italic: *...*  (but not inside bold tags)
    line = re.sub(r'(?<!\*)\*([^*]+?)\*(?!\*)', r'<i>\1</i>', line)
    # Links: [text](url)
    line = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', line)
    return line


def _format_status_bar(model: str, input_tokens: int, output_tokens: int,
                       cost: float, turns: int, cwd: str = "") -> str:
    """Build the status bar appended to each reply.

    Format: Opus-4.6(1M) · knowledge · ⎇ main · $0.21
    """
    def _model_short(m: str) -> str:
        # claude-opus-4-6[1m] → Opus-4.6(1M)
        m = m.replace("claude-", "")
        # Extract context window from brackets: [1m] → 1M
        ctx = ""
        if "[" in m:
            bracket = m[m.index("[") + 1 : m.index("]")]
            ctx = f"({bracket.upper()})"
            m = m[: m.index("[")]
        # opus-4-6 → Opus-4.6
        parts = m.split("-")
        if len(parts) >= 3:
            name = parts[0].capitalize()
            ver = ".".join(parts[1:])
            return f"{name}-{ver}{ctx}"
        return f"{m}{ctx}"

    items = []
    if model:
        items.append(_model_short(model))
    if cwd:
        # Show only the last directory name
        from pathlib import Path
        items.append(Path(cwd).name)
    if cost > 0:
        items.append(f"${cost:.2f}")
    if turns > 0:
        items.append(f"{turns} turns")
    return " · ".join(items)


class TelegramAdapter(FrontendAdapter):
    """Sends/receives messages via Telegram bot using claude -p subprocess."""

    def __init__(
        self, session_manager: SessionManager, tg_config: TelegramConfig
    ) -> None:
        super().__init__(session_manager)
        self.tg_config = tg_config
        self._app: Application | None = None

    def _user_key(self, user_id: int) -> str:
        return f"tg-{user_id}"

    def _is_allowed(self, user_id: int) -> bool:
        return user_id in self.tg_config.allowed_users

    async def start(self) -> None:
        token = self.tg_config.token
        self._app = (
            Application.builder()
            .token(token)
            .read_timeout(60)
            .write_timeout(60)
            .build()
        )
        self._app.add_handler(CommandHandler("start", self._cmd_start))
        self._app.add_handler(CommandHandler("new", self._cmd_new))
        self._app.add_handler(CommandHandler("status", self._cmd_status))
        self._app.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_message)
        )
        self._app.add_error_handler(self._error_handler)
        await self._app.initialize()
        await self._app.start()
        await self._app.updater.start_polling(drop_pending_updates=True)
        log.info("Telegram adapter started (subprocess mode)")

    async def stop(self) -> None:
        if self._app:
            await self._app.updater.stop()
            await self._app.stop()
            await self._app.shutdown()
            log.info("Telegram adapter stopped")

    @staticmethod
    async def _error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
        log.error("Telegram handler error: %s", context.error, exc_info=context.error)

    async def _cmd_start(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        user = update.effective_user
        if not user or not self._is_allowed(user.id):
            await update.message.reply_text("Unauthorized.")
            return
        await update.message.reply_text(
            "Terminal Bridge ready.\n"
            "Send any message to chat with Claude.\n\n"
            "Commands:\n"
            "/new [cwd] — start a new session\n"
            "/status — current session info"
        )

    async def _cmd_new(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        user = update.effective_user
        if not user or not self._is_allowed(user.id):
            return

        cwd = context.args[0] if context.args else None
        user_key = self._user_key(user.id)
        self.session_manager.reset_session(user_key, cwd=cwd)
        info = self.session_manager.get_session_info(user_key)
        await update.message.reply_text(
            f"New session created.\n"
            f"CWD: {info['cwd']}\n"
            f"Session: {info['session_id'][:8]}..."
        )

    async def _cmd_status(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        user = update.effective_user
        if not user or not self._is_allowed(user.id):
            return

        user_key = self._user_key(user.id)
        info = self.session_manager.get_session_info(user_key)
        if not info:
            await update.message.reply_text("No active session. Send a message to start one.")
            return

        status = "expired" if info["expired"] else "active"
        await update.message.reply_text(
            f"Session: {info['session_id'][:8]}...\n"
            f"Status: {status}\n"
            f"CWD: {info['cwd']}\n"
            f"Model: {info['model'] or 'default'}\n"
            f"Created: {info['created_at']}"
        )

    async def _handle_message(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        user = update.effective_user
        if not user or not self._is_allowed(user.id):
            return

        user_key = self._user_key(user.id)
        text = update.message.text

        # Send "thinking" indicator
        thinking = await update.message.reply_text("Thinking...")

        try:
            result = await self.session_manager.send_message(user_key, text)
        except Exception:
            log.exception("Error calling claude -p for user %s", user_key)
            await thinking.edit_text("Error: failed to get response from Claude.")
            return

        # Build reply with status bar
        info = self.session_manager.get_session_info(user_key)
        cwd = info["cwd"] if info else ""
        status_bar = _format_status_bar(
            result.model, result.input_tokens, result.output_tokens,
            result.total_cost_usd, result.num_turns, cwd=cwd,
        )
        footer = f"\n\n───\n{status_bar}"

        reply_text = result.text + footer
        formatted = _md_to_tg_html(reply_text)
        chunks = _split_message(formatted)

        # Edit the "thinking" message with the first chunk
        try:
            await thinking.edit_text(chunks[0], parse_mode=ParseMode.HTML)
        except Exception:
            # Fallback: try plain text if HTML parse fails
            try:
                await thinking.edit_text(chunks[0])
            except Exception:
                await update.message.reply_text(chunks[0])

        # Send remaining chunks as new messages
        for chunk in chunks[1:]:
            try:
                await update.message.reply_text(chunk, parse_mode=ParseMode.HTML)
            except Exception:
                await update.message.reply_text(chunk)
