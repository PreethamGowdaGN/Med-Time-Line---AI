"""Stage 5 — rule-based temporal reasoning engine.

Relations come from two independent sources:
  * date_comparison — interval algebra over normalised (possibly partial) dates. A partial
    date is an interval: "March 2024" = 2024-03-01..2024-03-31. Comparison is deterministic.
  * explicit_text — cue phrases in the source passage ("after the surgery",
    "prior to admission", "during the hospital stay") linked to the anchor event of that
    category in the same document.
No relation is created when neither source provides evidence. Disagreement between the two
sources, or between duplicate candidates, is reported as a conflict rather than resolved.

A fine-tuned BERT relation classifier (e.g. trained on i2b2-2012 TLINKs) can be added behind
the same interface as an extension; it is not part of this rule engine.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.nlp.event_extraction import ANCHOR_TO_CATEGORY, CUE_RE

PRECISION_RANK = {"day": 0, "month": 1, "year": 2, "unknown": 3}
INVERSE = {"BEFORE": "AFTER", "AFTER": "BEFORE", "EQUAL": "EQUAL", "OVERLAPS": "OVERLAPS", "UNKNOWN": "UNKNOWN"}
MAX_PAIRWISE = 400


class EventLike(Protocol):
    id: int
    document_id: int
    event_type: str
    event_date: date | None
    event_date_end: date | None
    date_precision: str
    source_page: int
    source_start: int
    source_text: str


@dataclass
class Relation:
    source_id: int
    target_id: int
    relation: str
    method: str
    evidence: str
    confidence: float | None = None


@dataclass
class Conflict:
    event_ids: list[int]
    kind: str
    message: str


def _interval(ev: EventLike) -> tuple[date, date] | None:
    if ev.event_date is None or ev.date_precision == "unknown":
        return None
    return ev.event_date, ev.event_date_end or ev.event_date


def interval_relation(a: EventLike, b: EventLike) -> tuple[str, bool]:
    """Relation of a to b. Returns (relation, swapped) — swapped=True means "b DURING a"."""
    ia, ib = _interval(a), _interval(b)
    if ia is None or ib is None:
        return "UNKNOWN", False
    (as_, ae), (bs, be) = ia, ib
    if ae < bs:
        return "BEFORE", False
    if as_ > be:
        return "AFTER", False
    if as_ == bs and ae == be:
        return "EQUAL", False
    if bs <= as_ and ae <= be:
        return "DURING", False
    if as_ <= bs and be <= ae:
        return "DURING", True
    return "OVERLAPS", False


def sort_key(ev: EventLike):
    iv = _interval(ev)
    return (
        iv[0] if iv else date.max,
        iv[1] if iv else date.max,
        PRECISION_RANK.get(ev.date_precision, 3),
        ev.document_id,
        ev.source_page,
        ev.source_start,
        ev.id,
    )


def order_events(events: list[EventLike], newest_first: bool = False) -> tuple[list[EventLike], list[EventLike]]:
    dated = sorted((e for e in events if _interval(e)), key=sort_key, reverse=newest_first)
    undated = sorted((e for e in events if not _interval(e)), key=lambda e: (e.document_id, e.source_page, e.source_start))
    return dated, undated


def _explicit_relations(events: list[EventLike]) -> list[Relation]:
    out = []
    by_doc: dict[int, list[EventLike]] = {}
    for e in events:
        by_doc.setdefault(e.document_id, []).append(e)
    for ev in events:
        for m in CUE_RE.finditer(ev.source_text):
            word, anchor = m.group(1).lower(), m.group(2).lower()
            cat = ANCHOR_TO_CATEGORY.get(anchor, "admission")  # "hospital stay" etc. → admission
            if cat == ev.event_type:
                continue
            candidates = [o for o in by_doc[ev.document_id] if o.event_type == cat and o.id != ev.id]
            if not candidates:
                continue  # no anchor event documented → no relation is assumed
            before_pos = [o for o in candidates if (o.source_page, o.source_start) <= (ev.source_page, ev.source_start)]
            target = (before_pos or candidates)[-1] if before_pos else candidates[0]
            rel = "DURING" if word == "during" else ("AFTER" if word in {"after", "following", "post", "since"} else "BEFORE")
            out.append(Relation(ev.id, target.id, rel, "explicit_text", f'Text cue "{m.group(0)}" (page {ev.source_page})'))
    return out


def _date_relations(events: list[EventLike]) -> list[Relation]:
    dated, _ = order_events(events)
    out: list[Relation] = []
    seen: set[tuple[int, int]] = set()

    def add(a: EventLike, b: EventLike):
        rel, swapped = interval_relation(a, b)
        if rel == "UNKNOWN":
            return
        src, tgt = (b, a) if swapped else (a, b)
        key = (min(src.id, tgt.id), max(src.id, tgt.id))
        if key in seen:
            return
        seen.add(key)
        fmt = lambda e: f"{e.event_date.isoformat()} ({e.date_precision})"  # noqa: E731
        out.append(Relation(src.id, tgt.id, rel, "date_comparison", f"{fmt(src)} vs {fmt(tgt)}"))

    # Consecutive events give the chronological chain without O(n^2) BEFORE edges.
    for a, b in zip(dated, dated[1:]):
        add(a, b)
    # Every pair whose intervals intersect (EQUAL / DURING / OVERLAPS).
    window = dated[:MAX_PAIRWISE]
    for i, a in enumerate(window):
        a_end = _interval(a)[1]
        for b in window[i + 1 :]:
            if _interval(b)[0] > a_end:
                break
            add(a, b)
    return out


def build_relationships(events: list[EventLike]) -> list[Relation]:
    return _explicit_relations(events) + _date_relations(events)


def detect_conflicts(
    events: list[EventLike], relations: list[Relation], duplicate_pairs: list[tuple[int, int, bool]] = ()
) -> list[Conflict]:
    by_id = {e.id: e for e in events}
    conflicts: list[Conflict] = []
    for r in relations:
        if r.method != "explicit_text" or r.relation not in ("BEFORE", "AFTER"):
            continue
        a, b = by_id.get(r.source_id), by_id.get(r.target_id)
        if not a or not b:
            continue
        date_rel, swapped = interval_relation(a, b)
        if date_rel in ("BEFORE", "AFTER") and not swapped and date_rel != r.relation:
            conflicts.append(
                Conflict([a.id, b.id], "text_vs_date",
                         f'Text says "{r.evidence}" ({r.relation}) but the dates place it {date_rel}.')
            )
    for a_id, b_id, date_conflict in duplicate_pairs:
        if date_conflict and a_id in by_id and b_id in by_id:
            a, b = by_id[a_id], by_id[b_id]
            conflicts.append(
                Conflict([a_id, b_id], "duplicate_date_mismatch",
                         f"Possibly the same {a.event_type.replace('_', ' ')} recorded with different dates "
                         f"({a.event_date} vs {b.event_date}).")
            )
    # Admission recorded after discharge within the same document.
    for doc_id in {e.document_id for e in events}:
        adm = [e for e in events if e.document_id == doc_id and e.event_type == "admission" and _interval(e)]
        dis = [e for e in events if e.document_id == doc_id and e.event_type == "discharge" and _interval(e)]
        for a in adm:
            for d in dis:
                if _interval(a)[0] > _interval(d)[1]:
                    conflicts.append(Conflict([a.id, d.id], "admission_after_discharge",
                                              "Admission date is later than the discharge date in the same document."))
    return conflicts
