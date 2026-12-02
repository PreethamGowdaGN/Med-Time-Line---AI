"""Stage 1 — text preprocessing.

Page text is cleaned *once*, at extraction time, and the cleaned text is what gets stored.
All character offsets used anywhere else (entities, events, source passages) refer to that
stored text, so a source passage can always be located exactly.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\x7f]")
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")
_SPACES = re.compile(r"[ \t ]+")
_MANY_NEWLINES = re.compile(r"\n{3,}")
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?…])\s+")


def clean_text(raw: str) -> str:
    """Normalise unicode/whitespace while preserving paragraph boundaries."""
    text = unicodedata.normalize("NFKC", raw).replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\f", "\n\n")
    text = _CONTROL.sub("", text)
    text = _HYPHEN_BREAK.sub(r"\1\2", text)  # re-join words hyphenated across line breaks
    text = "\n".join(_SPACES.sub(" ", line).strip() for line in text.split("\n"))
    text = _MANY_NEWLINES.sub("\n\n", text)
    return text.strip()


@dataclass(frozen=True)
class Span:
    text: str
    start: int
    end: int


def split_sentences(text: str) -> list[Span]:
    """Split into sentences, never crossing a line break (headers/list items have no full stop)."""
    out: list[Span] = []
    pos = 0
    for line in text.split("\n"):
        line_start = pos
        pos += len(line) + 1
        if not line.strip():
            continue
        start = 0
        for boundary in _SENTENCE_BOUNDARY.finditer(line):
            end = boundary.start()
            s = line[start:end].strip()
            if not s:
                start = boundary.end()
                continue
            sentence_start = line_start + start + len(line[start:end]) - len(line[start:end].lstrip())
            out.append(Span(s, sentence_start, sentence_start + len(s)))
            start = boundary.end()
        s = line[start:].strip()
        if s:
            sentence_start = line_start + start + len(line[start:]) - len(line[start:].lstrip())
            out.append(Span(s, sentence_start, sentence_start + len(s)))
    return out


def chunk_sentences(sentences: list[Span], max_chars: int = 1000) -> list[Span]:
    """Group consecutive sentences into chunks that stay well under BERT's 512-token limit.

    Chunks are returned as spans of the original text (start/end offsets preserved). A single
    sentence longer than max_chars is split on whitespace.
    """
    chunks: list[Span] = []
    cur: list[Span] = []

    def flush():
        if cur:
            chunks.append(Span("", cur[0].start, cur[-1].end))
            cur.clear()

    for s in sentences:
        if s.end - s.start > max_chars:
            flush()
            start = s.start
            while start < s.end:
                end = min(start + max_chars, s.end)
                if end < s.end:
                    cut = s.text.rfind(" ", 0, end - s.start)
                    if cut > start - s.start:
                        end = s.start + cut
                chunks.append(Span("", start, end))
                start = end
            continue
        if cur and s.end - cur[0].start > max_chars:
            flush()
        cur.append(s)
    flush()
    return chunks


def with_text(spans: list[Span], text: str) -> list[Span]:
    return [Span(text[s.start : s.end], s.start, s.end) for s in spans]
