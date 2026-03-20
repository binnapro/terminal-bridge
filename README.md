# Terminal Bridge

Terminal-as-a-Service daemon for remotely controlling local CLI sessions via Telegram, Web, or WeChat.

通过 Telegram / Web / WeChat 远程操控本地 CLI 会话的守护进程。独立运行，不依赖 Claude Code 进程。

## Architecture

Dual-mode design — different frontends use different communication patterns:

```
Telegram → SessionManager → claude -p subprocess (request-response)
Web/WS   → SessionManager → tmux session + OutputDetector (push)
```

- **Telegram**: Calls `claude -p --output-format json` per message, returns structured JSON result
- **Web**: Maintains a persistent tmux session, streams output via WebSocket
- **Session management**: UUID per user, 7-day auto-rotation, persisted to `~/.config/terminal-bridge/sessions.json`

## Requirements

- Python 3.11+
- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) CLI (for `claude -p`)
- tmux (for Web frontend)
- A Telegram Bot Token (for Telegram frontend)

## Installation

```bash
git clone https://github.com/binnapro/terminal-bridge.git
cd terminal-bridge
pip install -e ".[dev]"
```

## Configuration

```bash
# Copy example config
cp config.example.toml ~/.config/terminal-bridge/config.toml

# Edit to add your Telegram user ID and preferences
```

Key config options:

```toml
[general]
default_cwd = "~"           # Working directory for Claude sessions
session_ttl_days = 7         # Session expiry

[claude]
permission_mode = "auto"     # Claude Code permission mode
model = "opus"               # Default model

[telegram]
enabled = true
token_file = "~/.claude/channels/telegram-local/.env"
allowed_users = []           # Your Telegram user ID, e.g. [123456789]

[web]
enabled = true
host = "127.0.0.1"
port = 8765
```

## Usage

```bash
# Foreground
bridge start

# Or via Python module
python -m terminal_bridge start
```

### As a macOS Daemon

```bash
bridge install    # Install launchd service
bridge uninstall  # Uninstall
bridge status     # Check status
bridge stop       # Stop daemon
```

### Telegram Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome message |
| `/new [cwd]` | Start a new session (optionally set working directory) |
| `/status` | Current session info |

## Project Structure

```
src/terminal_bridge/
├── core/
│   ├── claude_session.py    # claude -p subprocess wrapper + JSON parsing
│   ├── session_store.py     # User → session persistence (7-day TTL)
│   ├── session_manager.py   # Unified manager (subprocess + tmux modes)
│   ├── tmux.py              # tmux CLI wrapper (Web frontend)
│   └── output_detector.py   # Output polling (Web frontend)
├── frontends/
│   ├── telegram.py          # Telegram Bot adapter (subprocess mode)
│   ├── web.py               # FastAPI + WebSocket adapter (tmux mode)
│   └── wechat.py            # WeChat adapter (experimental)
├── daemon/                  # launchd + PID management
└── app.py                   # Main orchestrator
```

## Related

- [telegram-local-mcp](https://github.com/binnapro/telegram-local-mcp) — MCP plugin approach: runs inside Claude Code, full tool access, pull-based messaging

## License

MIT
