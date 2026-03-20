# Terminal Bridge

Terminal-as-a-Service 守护进程，通过 Telegram / Web / WeChat 远程操控本地 CLI 会话。

## 架构

双模式并存：

```
Telegram → FrontendAdapter → SessionManager → claude -p subprocess (请求-响应)
Web/WS   → FrontendAdapter → SessionManager → TmuxSession + OutputDetector (推送)
```

- **Telegram**：使用 `claude -p --output-format json` subprocess 模式，每条消息一次调用
- **Web**：仍用 tmux 会话 + WebSocket 推送（适合实时流）
- Session 按用户分配 UUID，7 天自动轮转，持久化到 `~/.config/terminal-bridge/sessions.json`

## 目录结构

- `src/terminal_bridge/core/` — 会话管理
  - `claude_session.py` — Claude subprocess 封装（`claude -p` 调用 + JSON 解析）
  - `session_store.py` — 用户 → session 映射持久化
  - `session_manager.py` — 统一管理器（subprocess + tmux 双模式）
  - `tmux.py` — tmux CLI 封装（Web adapter 使用）
  - `output_detector.py` — 输出轮询检测（Web adapter 使用）
- `src/terminal_bridge/frontends/` — Telegram / Web / WeChat 适配器
- `src/terminal_bridge/daemon/` — launchd plist + PID 管理
- `static/` — Web UI

## 开发

```bash
# 安装（开发模式）
pip install -e ".[dev]"

# 前台启动
bridge start

# 或直接
python -m terminal_bridge start
```

## 配置

配置文件: `~/.config/terminal-bridge/config.toml`

首次使用可从 `config.example.toml` 复制。

## 守护进程

```bash
bridge install    # 安装 launchd 服务
bridge uninstall  # 卸载
bridge status     # 查看状态
bridge stop       # 停止
```

## Telegram 命令

- `/start` — 欢迎信息
- `/new [cwd]` — 手动创建新 session（可指定工作目录）
- `/status` — 查看当前 session 状态

## 约定

- 异步优先：所有 IO 操作用 asyncio
- Telegram 用 subprocess 模式，Web 用 tmux 推送模式
- Telegram Bot Token 复用 `~/.claude/channels/telegram-local/.env`
- Session 持久化: `~/.config/terminal-bridge/sessions.json`
