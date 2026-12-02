"""Stage 2 — medical named entity recognition.

Combines:
  * BioBERT token classification (DISEASE, MEDICATION from the default checkpoints) — scored.
  * Lexicons for SYMPTOM, PROCEDURE, TEST, BODY_PART — unscored (confidence=None).
  * Regular expressions for DOSAGE — unscored.
  * Temporal expressions as DATE entities — unscored.
When spans overlap, model entities win over lexicon/regex ones.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from app.config import get_settings
from app.nlp import lexicons
from app.nlp.preprocessing import Span, chunk_sentences, split_sentences
from app.nlp.temporal_extraction import TemporalExpression


@dataclass
class Entity:
    text: str
    type: str
    start: int
    end: int
    confidence: float | None
    method: str

    @property
    def scored(self) -> bool:
        return self.confidence is not None


DOSAGE_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s?(?:mg|mcg|µg|g|ml|mL|iu|IU|units?)\b(?!\s?/\s?(?:d?l|ml|mmol)\b)"
    r"(?:\s?(?:/\s?(?:day|dose|kg))|\s+(?:once|twice|thrice)\s+(?:daily|a\s+day)|\s+(?:od|bd|bid|tds|tid|qid|hs|sos|daily|at\s+night))?",
    re.I,
)
FREQ_RE = re.compile(r"\b(?:once|twice|thrice)\s+daily\b|\b[01]-[01]-[01]\b", re.I)


@lru_cache
def _lexicon_patterns(include_core: bool) -> list[tuple[str, re.Pattern]]:
    groups = [
        ("SYMPTOM", lexicons.SYMPTOMS),
        ("PROCEDURE", lexicons.PROCEDURES),
        ("TEST", lexicons.TESTS),
        ("BODY_PART", lexicons.BODY_PARTS),
    ]
    if include_core:
        groups = [("DISEASE", lexicons.DISEASES), ("MEDICATION", lexicons.MEDICATIONS), *groups]
    pats = []
    for label, terms in groups:
        alt = "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))
        pats.append((label, re.compile(rf"(?<![\w-])(?:{alt})(?![\w-])", re.I)))
    return pats


def lexicon_entities(text: str, include_core: bool) -> list[Entity]:
    out = []
    for label, pat in _lexicon_patterns(include_core):
        for m in pat.finditer(text):
            out.append(Entity(m.group(0), label, m.start(), m.end(), None, "lexicon"))
    for m in DOSAGE_RE.finditer(text):
        out.append(Entity(m.group(0), "DOSAGE", m.start(), m.end(), None, "regex"))
    for m in FREQ_RE.finditer(text):
        out.append(Entity(m.group(0), "DOSAGE", m.start(), m.end(), None, "regex"))
    return out


def biobert_entities(text: str, ner=None) -> list[Entity]:
    from app.nlp.biobert_model import get_biobert_ner

    ner = ner or get_biobert_ner()
    min_score = get_settings().ner_min_score
    out = []
    for chunk in chunk_sentences(split_sentences(text)):
        for raw in ner.predict(text[chunk.start : chunk.end], offset=chunk.start):
            if raw.score < min_score:
                continue
            out.append(Entity(raw.text, raw.label, raw.start, raw.end, round(raw.score, 4), f"biobert:{raw.model}"))
    return out


def _resolve_overlaps(entities: list[Entity]) -> list[Entity]:
    # Prefer scored (model) entities, then longer spans.
    ranked = sorted(entities, key=lambda e: (not e.scored, -(e.end - e.start), e.start))
    kept: list[Entity] = []
    for e in ranked:
        if any(e.start < k.end and e.end > k.start for k in kept):
            continue
        kept.append(e)
    return sorted(kept, key=lambda e: e.start)


def extract_entities(
    text: str, temporal: list[TemporalExpression] | None = None, ner=None
) -> list[Entity]:
    mode = get_settings().nlp_mode
    ents: list[Entity] = []
    if mode == "biobert" or ner is not None:
        ents.extend(biobert_entities(text, ner))
        ents.extend(lexicon_entities(text, include_core=False))
    else:
        ents.extend(lexicon_entities(text, include_core=True))
    for t in temporal or []:
        if t.kind in ("absolute", "relative"):
            ents.append(Entity(t.text, "DATE", t.start, t.end, None, "temporal-regex"))
        elif t.kind == "duration":
            ents.append(Entity(t.text, "DURATION", t.start, t.end, None, "temporal-regex"))
    return _resolve_overlaps(ents)


def entities_in(entities: list[Entity], span: Span) -> list[Entity]:
    return [e for e in entities if e.start >= span.start and e.end <= span.end]


def extractor_label(ner=None) -> str:
    s = get_settings()
    if s.nlp_mode == "biobert" or ner is not None:
        models = ner.model_names if ner is not None else s.ner_model_list
        return "biobert[" + ",".join(models) + "]+lexicon"
    return "lexicon-only (development mode — no model)"
