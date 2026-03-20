"""TOML configuration loader."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


CONFIG_PATH = Path("~/.config/terminal-bridge/config.toml").expanduser()


@dataclass
class TmuxConfig:
    poll_interval: float = 0.5
    debounce_timeout: float = 1.5
    session_prefix: str = "tb-"


@dataclass
class TelegramConfig:
    enabled: bool = True
    token_file: str = "~/.claude/channels/telegram-local/.env"
    allowed_users: list[int] = field(default_factory=list)

    @property
    def token(self) -> str:
        path = Path(self.token_file).expanduser()
        if not path.exists():
            raise FileNotFoundError(f"Token file not found: {path}")
        for line in path.read_text().splitlines():
            line = line.strip()
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
        raise ValueError(f"TELEGRAM_BOT_TOKEN not found in {path}")


@dataclass
class WebConfig:
    enabled: bool = True
    host: str = "127.0.0.1"
    port: int = 8765


@dataclass
class WechatConfig:
    enabled: bool = False


@dataclass
class ClaudeConfig:
    permission_mode: str = "auto"
    model: str = "opus"
    extra_args: list[str] = field(default_factory=list)


@dataclass
class AppConfig:
    default_cli: str = "claude"
    default_cwd: str = "~"
    session_ttl_days: int = 7
    tmux: TmuxConfig = field(default_factory=TmuxConfig)
    claude: ClaudeConfig = field(default_factory=ClaudeConfig)
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    web: WebConfig = field(default_factory=WebConfig)
    wechat: WechatConfig = field(default_factory=WechatConfig)


def _apply(dc: Any, data: dict) -> None:
    for k, v in data.items():
        if hasattr(dc, k):
            setattr(dc, k, v)


def load_config(path: Path | None = None) -> AppConfig:
    path = path or CONFIG_PATH
    cfg = AppConfig()
    if not path.exists():
        return cfg
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    if "general" in raw:
        _apply(cfg, raw["general"])
    if "tmux" in raw:
        _apply(cfg.tmux, raw["tmux"])
    if "claude" in raw:
        _apply(cfg.claude, raw["claude"])
    if "telegram" in raw:
        _apply(cfg.telegram, raw["telegram"])
    if "web" in raw:
        _apply(cfg.web, raw["web"])
    if "wechat" in raw:
        _apply(cfg.wechat, raw["wechat"])
    return cfg
