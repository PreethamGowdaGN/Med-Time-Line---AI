"""Stage 7 — timeline generation.

Dated events are sorted by their normalised interval; events without a reliable date are
returned in a separate list and are never given an invented date.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.nlp.temporal_reasoning import Conflict, EventLike, order_events


@dataclass
class TimelineItem:
    event: EventLike
    uncertain_date: bool
    uncertainty_reasons: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)


def _uncertainty(ev) -> list[str]:
    reasons = []
    if ev.date_precision in ("month", "year"):
        reasons.append(f"date known only to the {ev.date_precision}")
    if ev.date_source == "document_header":
        reasons.append("date taken from the document header, not the passage")
    if ev.date_source == "relative":
        reasons.append(f'date computed from a relative expression ("{ev.date_text}")')
    return reasons


def generate_timeline(events: list[EventLike], conflicts: list[Conflict], newest_first: bool = False):
    by_event: dict[int, list[str]] = {}
    for c in conflicts:
        for eid in c.event_ids:
            by_event.setdefault(eid, []).append(c.message)
    dated, undated = order_events(events, newest_first=newest_first)

    def item(e):
        reasons = _uncertainty(e)
        return TimelineItem(e, bool(reasons), reasons, by_event.get(e.id, []))

    return [item(e) for e in dated], [item(e) for e in undated]
