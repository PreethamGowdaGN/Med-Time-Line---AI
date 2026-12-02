"""Stage 6 — duplicate event candidate detection with Sentence-BERT.

Events from *different* documents are compared only when they share an event category.
Semantic similarity alone never merges anything: a pair becomes a *candidate* that a user
confirms or rejects. Pairs whose dates are incompatible are only proposed when they are
near-identical, and are then flagged as a possible date conflict.
"""
from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass

from app.config import get_settings
from app.nlp.temporal_reasoning import EventLike, interval_relation

logger = logging.getLogger("medtimeline.nlp")

_STOP = set("the a an of and or to in on at for with was were is are by from patient pt".split())


class Embedder:
    method: str

    def similarity_matrix(self, texts: list[str]) -> list[list[float]]:  # pragma: no cover - interface
        raise NotImplementedError


class SbertEmbedder(Embedder):
    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model_name)
        self.method = f"sbert:{model_name}"

    def similarity_matrix(self, texts: list[str]) -> list[list[float]]:
        emb = self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        return emb @ emb.T


class LexicalEmbedder(Embedder):
    """Token-overlap (Jaccard) fallback used when Sentence-BERT cannot be loaded.
    Recorded as method "lexical-jaccard" so it is never presented as SBERT output."""

    method = "lexical-jaccard"

    @staticmethod
    def _tokens(t: str) -> set[str]:
        return {w for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in _STOP}

    def similarity_matrix(self, texts: list[str]) -> list[list[float]]:
        toks = [self._tokens(t) for t in texts]
        n = len(texts)
        m = [[0.0] * n for _ in range(n)]
        for i in range(n):
            m[i][i] = 1.0
            for j in range(i + 1, n):
                u = toks[i] | toks[j]
                m[i][j] = m[j][i] = (len(toks[i] & toks[j]) / len(u)) if u else 0.0
        return m


_embedder: Embedder | None = None
_lock = threading.Lock()


def get_embedder() -> Embedder:
    global _embedder
    with _lock:
        if _embedder is None:
            s = get_settings()
            if s.nlp_mode == "lexicon":
                _embedder = LexicalEmbedder()
            else:
                try:
                    _embedder = SbertEmbedder(s.sbert_model)
                except Exception as exc:  # model download blocked, etc.
                    logger.warning("Sentence-BERT unavailable (%s); using lexical-jaccard fallback", exc)
                    _embedder = LexicalEmbedder()
        return _embedder


def set_embedder(e: Embedder | None) -> None:
    global _embedder
    _embedder = e


@dataclass
class DuplicateCandidateResult:
    event_a_id: int
    event_b_id: int
    similarity: float
    method: str
    date_conflict: bool


def _text(ev) -> str:
    return f"{ev.event_type.replace('_', ' ')}: {ev.title}. {ev.description}"


def find_duplicate_candidates(events: list[EventLike], embedder: Embedder | None = None) -> list[DuplicateCandidateResult]:
    embedder = embedder or get_embedder()
    if len(events) < 2:
        return []
    threshold = get_settings().duplicate_threshold
    if isinstance(embedder, LexicalEmbedder):
        threshold = min(threshold, 0.55)  # Jaccard scores run lower than cosine similarity
    strict = min(0.99, threshold + 0.1)
    sims = embedder.similarity_matrix([_text(e) for e in events])
    out = []
    for i, a in enumerate(events):
        for j in range(i + 1, len(events)):
            b = events[j]
            if a.document_id == b.document_id or a.event_type != b.event_type:
                continue
            s = float(sims[i][j])
            if s < threshold:
                continue
            rel, _ = interval_relation(a, b)
            compatible = rel in ("EQUAL", "DURING", "OVERLAPS", "UNKNOWN")
            if compatible:
                out.append(DuplicateCandidateResult(a.id, b.id, round(s, 4), embedder.method, False))
            elif s >= strict and a.date_precision == "day" and b.date_precision == "day":
                out.append(DuplicateCandidateResult(a.id, b.id, round(s, 4), embedder.method, True))
    return out
