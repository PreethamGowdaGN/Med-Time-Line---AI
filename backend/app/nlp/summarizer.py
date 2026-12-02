"""Stage 8 — source-grounded summary.

Purely extractive: every line of the summary is an extracted event title/passage with its
date and source reference. Nothing is generated, paraphrased or inferred, so the summary
cannot contain information that is absent from the documents. By default only events a user
has verified or corrected are included.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.nlp.temporal_reasoning import order_events

DISCLAIMER = (
    "Automatically generated document summary. It lists information extracted from the "
    "uploaded documents and is not a clinical assessment, diagnosis or treatment recommendation."
)

SECTIONS = [
    ("consultations", "Recorded consultations", {"consultation", "admission", "discharge"}),
    ("conditions", "Documented conditions", {"diagnosis"}),
    ("procedures", "Recorded procedures", {"procedure"}),
    ("medications", "Medication mentions", {"prescription"}),
    ("laboratory", "Laboratory reports", {"lab_test"}),
    ("follow_up", "Follow-up events", {"follow_up"}),
]


@dataclass
class SummaryLine:
    event_id: int
    date_display: str
    title: str
    passage: str
    document: str
    page: int
    verification_status: str


def date_display(ev) -> str:
    if ev.event_date is None or ev.date_precision == "unknown":
        return "Date not stated"
    if ev.date_precision == "year":
        return str(ev.event_date.year)
    if ev.date_precision == "month":
        return ev.event_date.strftime("%B %Y")
    return ev.event_date.strftime("%d %b %Y")


def build_summary(events, include_unverified: bool = False) -> dict:
    eligible = {"verified", "corrected"} | ({"pending"} if include_unverified else set())
    used = [e for e in events if e.verification_status in eligible and e.duplicate_of_id is None]
    dated, undated = order_events(used)
    ordered = dated + undated
    sections = []
    for key, label, types in SECTIONS:
        lines = [
            SummaryLine(e.id, date_display(e), e.title, e.source_text, e.document.filename if e.document else "", e.source_page, e.verification_status)
            for e in ordered
            if e.event_type in types
        ]
        sections.append({"key": key, "label": label, "items": lines})
    return {
        "disclaimer": DISCLAIMER,
        "include_unverified": include_unverified,
        "events_included": len(used),
        "events_excluded_unverified": sum(1 for e in events if e.verification_status == "pending") if not include_unverified else 0,
        "sections": sections,
    }
