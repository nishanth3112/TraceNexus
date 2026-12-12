"""Split a document into chunks of at most ~400 tokens, along paragraphs, with a short overlap."""

import re

MAX_TOKENS = 400
OVERLAP_TOKENS = 50
# A piece plus the overlap and a paragraph break must still fit in one chunk.
_PIECE_CHARS = (MAX_TOKENS - OVERLAP_TOKENS - 2) * 4


def estimate_tokens(text: str) -> int:
    """About 4 characters per token, the same estimate the gateway uses."""
    return (len(text) + 3) // 4


def _windows(paragraph: str, limit: int) -> list[str]:
    """Consecutive runs of whole words, each at most `limit` characters."""
    windows: list[str] = []
    current = ""
    for word in paragraph.split():
        candidate = f"{current} {word}" if current else word
        if current and len(candidate) > limit:
            windows.append(current)
            current = word
        else:
            current = candidate
    return windows + [current] if current else windows


def _pieces(text: str) -> list[str]:
    pieces: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        paragraph = paragraph.strip()
        if len(paragraph) <= _PIECE_CHARS:
            pieces += [paragraph] if paragraph else []
        else:
            pieces += _windows(paragraph, _PIECE_CHARS)
    return pieces


def _tail(chunk: str) -> str:
    """The last whole words of a chunk, about OVERLAP_TOKENS long, to open the next one."""
    return _windows(chunk[-OVERLAP_TOKENS * 4 :], OVERLAP_TOKENS * 4)[-1].partition(" ")[2]


def chunk_text(text: str) -> list[str]:
    chunks: list[str] = []
    current = ""
    for piece in _pieces(text):
        candidate = f"{current}\n\n{piece}" if current else piece
        if current and estimate_tokens(candidate) > MAX_TOKENS:
            chunks.append(current)
            current = f"{_tail(current)}\n\n{piece}"
        else:
            current = candidate
    return chunks + [current] if current else chunks
