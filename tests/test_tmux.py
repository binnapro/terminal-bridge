"""Tests for TmuxSession (requires tmux installed)."""

import asyncio
import pytest
from terminal_bridge.core.tmux import TmuxSession


TEST_SESSION = "tb-test-unit"


@pytest.fixture
async def session():
    s = TmuxSession(name=TEST_SESSION)
    yield s
    # Cleanup
    if await s.exists():
        await s.destroy()


async def test_create_and_destroy(session):
    await session.create()
    assert await session.exists()
    await session.destroy()
    assert not await session.exists()


async def test_send_keys_and_capture(session):
    await session.create()
    await session.send_keys("echo TB_TEST_OUTPUT")
    await asyncio.sleep(0.5)
    output = await session.capture_pane()
    assert "TB_TEST_OUTPUT" in output


async def test_double_create_is_safe(session):
    await session.create()
    await session.create()  # Should not raise
    assert await session.exists()
