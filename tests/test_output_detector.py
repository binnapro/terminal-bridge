"""Tests for OutputDetector."""

import asyncio
import pytest
from unittest.mock import AsyncMock, patch
from terminal_bridge.core.output_detector import OutputDetector
from terminal_bridge.core.tmux import TmuxSession


async def test_extract_new_output():
    detector = OutputDetector(
        session=AsyncMock(spec=TmuxSession),
        session_id="test",
        callback=AsyncMock(),
    )

    old = "line1\nline2\nline3"
    new = "line1\nline2\nline3\nnew_line4\nnew_line5"
    result = detector._extract_new_output(old, new)
    assert "new_line4" in result
    assert "new_line5" in result


async def test_extract_empty_old():
    detector = OutputDetector(
        session=AsyncMock(spec=TmuxSession),
        session_id="test",
        callback=AsyncMock(),
    )

    result = detector._extract_new_output("", "some output")
    assert result == "some output"


async def test_extract_identical():
    detector = OutputDetector(
        session=AsyncMock(spec=TmuxSession),
        session_id="test",
        callback=AsyncMock(),
    )

    result = detector._extract_new_output("same\ncontent", "same\ncontent")
    assert result == ""
