"""ANSI escape code stripping."""

from __future__ import annotations

import re

# Matches all common ANSI escape sequences:
# - CSI sequences: ESC [ ... final_byte
# - OSC sequences: ESC ] ... ST (string terminator)
# - Simple two-char escapes: ESC + single char
_ANSI_RE = re.compile(
    r"""
    \x1b              # ESC
    (?:
        \[[\x30-\x3f]*[\x20-\x2f]*[\x40-\x7e]  # CSI sequences
      | \][^\x07\x1b]*(?:\x07|\x1b\\)            # OSC sequences
      | [\x20-\x2f]*[\x40-\x5f]                  # Two-char escapes
    )
    | [\x00-\x08\x0b\x0c\x0e-\x1f]              # Other control chars (keep \n \r \t)
    """,
    re.VERBOSE,
)


def strip_ansi(text: str) -> str:
    """Remove ANSI escape codes and control characters from text."""
    return _ANSI_RE.sub("", text)
