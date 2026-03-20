"""Tests for ANSI stripping."""

from terminal_bridge.core.ansi import strip_ansi


def test_strip_csi_color():
    assert strip_ansi("\x1b[31mhello\x1b[0m") == "hello"


def test_strip_csi_cursor():
    assert strip_ansi("\x1b[2J\x1b[H") == ""


def test_strip_osc():
    assert strip_ansi("\x1b]0;title\x07text") == "text"


def test_preserves_newlines_and_tabs():
    assert strip_ansi("line1\n\tline2") == "line1\n\tline2"


def test_strips_control_chars():
    assert strip_ansi("hello\x01\x02world") == "helloworld"


def test_plain_text_unchanged():
    text = "Hello, World! 123"
    assert strip_ansi(text) == text


def test_complex_sequence():
    raw = "\x1b[1;32m➜\x1b[0m \x1b[36m~/project\x1b[0m $ ls"
    assert strip_ansi(raw) == "➜ ~/project $ ls"
