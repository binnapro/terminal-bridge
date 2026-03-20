"""CLI entry point — click-based."""

from __future__ import annotations

import click


@click.group()
def main() -> None:
    """Terminal Bridge — remote control CLI sessions."""


@main.command()
@click.option("--config", "-c", default=None, help="Path to config.toml")
def start(config: str | None) -> None:
    """Start Terminal Bridge in foreground."""
    from pathlib import Path

    from terminal_bridge.app import run
    from terminal_bridge.config import load_config

    cfg = load_config(Path(config) if config else None)
    run(cfg)


@main.command()
def stop() -> None:
    """Stop the running daemon."""
    from terminal_bridge.daemon.pidfile import read_pid, send_signal
    import signal

    pid = read_pid()
    if pid:
        send_signal(pid, signal.SIGTERM)
        click.echo(f"Sent SIGTERM to PID {pid}")
    else:
        click.echo("No running instance found.")


@main.command()
def status() -> None:
    """Show daemon status."""
    from terminal_bridge.daemon.pidfile import read_pid, is_running

    pid = read_pid()
    if pid and is_running(pid):
        click.echo(f"Running (PID {pid})")
    else:
        click.echo("Not running")


@main.command()
def install() -> None:
    """Install launchd service (macOS)."""
    from terminal_bridge.daemon.launchd import install_service

    install_service()
    click.echo("Launchd service installed. Run: launchctl load ~/Library/LaunchAgents/com.terminal-bridge.daemon.plist")


@main.command()
def uninstall() -> None:
    """Uninstall launchd service."""
    from terminal_bridge.daemon.launchd import uninstall_service

    uninstall_service()
    click.echo("Launchd service uninstalled.")


if __name__ == "__main__":
    main()
