"""Stage 3 — medical event extraction.

Events are found sentence by sentence with trigger patterns (verbs and section labels such as
"admitted", "underwent", "Date of visit:") combined with the entities from Stage 2. A simple
NegEx-style check drops negated mentions ("no history of surgery"). Each event keeps its
exact source passage and offsets, its supporting entities, and the date expression chosen
for it. Event confidence is the mean BioBERT probability of its supporting entities; when no
model-scored entity supports an event its confidence is None rather than an invented number.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from app.nlp.entity_extraction import Entity, entities_in
from app.nlp.preprocessing import Span, split_sentences
from app.nlp.temporal_extraction import TemporalExpression, copy_expr, resolve_relative

CATEGORY_LABELS = {
    "admission": "Hospital admission",
    "discharge": "Hospital discharge",
    "consultation": "Consultation",
    "diagnosis": "Documented condition",
    "procedure": "Procedure",
    "prescription": "Medication / prescription",
    "lab_test": "Laboratory test / investigation",
    "follow_up": "Follow-up",
}

TRIGGERS: dict[str, re.Pattern] = {
    "admission": re.compile(
        r"\b(admitted|admission|hospitali[sz]ed|hospitali[sz]ation|presented\s+to\s+(?:the\s+)?(?:emergency|casualty|er\b))",
        re.I,
    ),
    "discharge": re.compile(r"\b(discharged|date\s+of\s+discharge|discharge\s+date)\b", re.I),
    "consultation": re.compile(
        r"\b(consult(?:ation|ed)?|seen\s+(?:in|at|by)|visit(?:ed)?|reviewed\s+in\s+(?:the\s+)?clinic|presented\s+to\s+(?:the\s+)?clinic)\b",
        re.I,
    ),
    "diagnosis": re.compile(
        r"\b(diagnosed|diagnosis|impression|known\s+case\s+of|k/c/o|found\s+to\s+have|history\s+of|confirmed)\b",
        re.I,
    ),
    "procedure": re.compile(r"\b(underwent|performed|undergo|operated|procedure)\b", re.I),
    "prescription": re.compile(
        r"\b(prescribed|started\s+on|initiated|commenced|continued?|added|switched\s+to|increased|reduced|"
        r"dose\s+(?:changed|adjusted)|medications?|rx|tab\.?|tablet|cap\.?|inj\.?)\b",
        re.I,
    ),
    "lab_test": re.compile(r"\b(lab(?:oratory)?|test(?:s|ed)?|reports?|results?|investigations?|levels?|showed|revealed)\b", re.I),
    "follow_up": re.compile(r"\b(follow[\s-]?up|review\s+(?:after|in)|revisit|next\s+visit|return\s+(?:to\s+clinic\s+)?in|re-?evaluat\w*)\b", re.I),
}

# Which entity types can trigger a category on their own (without a trigger word).
ENTITY_TRIGGERS = {"procedure": {"PROCEDURE"}, "lab_test": {"TEST"}}
# Which entity types must be present for a trigger word to count.
REQUIRES_ENTITY = {
    "prescription": {"MEDICATION"},
    "lab_test": {"TEST"},
    "diagnosis": {"DISEASE"},
}
TITLE_ENTITY = {
    "admission": ("DISEASE", "SYMPTOM"),
    "discharge": ("DISEASE",),
    "consultation": ("SYMPTOM", "DISEASE"),
    "diagnosis": ("DISEASE",),
    "procedure": ("PROCEDURE",),
    "prescription": ("MEDICATION",),
    "lab_test": ("TEST",),
    "follow_up": (),
}
NEGATION = re.compile(r"\b(no|not|denies|denied|without|negative\s+for|ruled\s+out|absence\s+of|nil)\b[^.;:]{0,40}$", re.I)
PLANNED = re.compile(r"\b(advised|planned|recommended|scheduled\s+for|to\s+undergo|will\s+undergo|is\s+due)\b", re.I)
DISCHARGE_MEDS = re.compile(r"^\s*discharge\s+(medications?|prescription)", re.I)
HEADING = re.compile(r"^[A-Z0-9 &/\-]{3,60}:?$")

ANCHOR_TO_CATEGORY = {
    "admission": "admission", "presentation": "admission", "discharge": "discharge",
    "surgery": "procedure", "procedure": "procedure", "operation": "procedure",
    "angiography": "procedure", "angioplasty": "procedure", "consultation": "consultation",
    "visit": "consultation", "diagnosis": "diagnosis", "pci": "procedure", "stenting": "procedure",
    "stent placement": "procedure", "cabg": "procedure",
}
CUE_RE = re.compile(
    r"\b(after|following|post|since|before|prior\s+to|during)\s+(?:the\s+|his\s+|her\s+|their\s+)?"
    r"(admission|discharge|surgery|procedure|operation|angiography|angioplasty|pci|stenting|stent\s+placement|cabg|consultation|visit|diagnosis|hospital\s+stay|hospitali[sz]ation|stay)\b",
    re.I,
)


@dataclass
class RelationCue:
    relation: str  # AFTER | BEFORE | DURING (relation of this event to the anchor event)
    anchor_category: str
    evidence: str


@dataclass
class ExtractedEvent:
    event_type: str
    title: str
    description: str
    page: int
    source_text: str
    source_start: int
    source_end: int
    entities: list[Entity]
    confidence: float | None
    method: str
    event_date: date | None = None
    event_date_end: date | None = None
    date_precision: str = "unknown"
    date_text: str | None = None
    date_source: str = "none"
    date_notes: list[str] = field(default_factory=list)
    cues: list[RelationCue] = field(default_factory=list)


@dataclass
class DocumentContext:
    """State carried across pages of one document."""

    reference_date: date | None
    events: list[ExtractedEvent] = field(default_factory=list)

    def last_dated(self) -> ExtractedEvent | None:
        for ev in reversed(self.events):
            if ev.date_precision != "unknown":
                return ev
        return None

    def last_of(self, category: str) -> ExtractedEvent | None:
        for ev in reversed(self.events):
            if ev.event_type == category and ev.date_precision != "unknown":
                return ev
        return None


def _negated(sentence: str, trigger_start_in_sentence: int) -> bool:
    return bool(NEGATION.search(sentence[:trigger_start_in_sentence]))


def _find_trigger(category: str, sent: Span, ents: list[Entity]) -> int | None:
    """Return the sentence-relative position of a valid (non-negated) trigger, or None."""
    types = {e.type for e in ents}
    required = REQUIRES_ENTITY.get(category)
    # Words inside a cue phrase ("two days after the procedure") refer to another event.
    cue_spans = [(m.start(), m.end()) for m in CUE_RE.finditer(sent.text)]
    for m in TRIGGERS[category].finditer(sent.text):
        if any(s <= m.start() < e for s, e in cue_spans):
            continue
        if category == "discharge" and re.match(r"discharge\s+(summary|medications?|advice)", sent.text[m.start():], re.I):
            continue
        if required and not (types & required):
            continue
        if not _negated(sent.text, m.start()):
            return m.start()
    for etype in ENTITY_TRIGGERS.get(category, ()):  # e.g. a PROCEDURE entity alone
        for e in ents:
            if e.type == etype and not _negated(sent.text, e.start - sent.start):
                return e.start - sent.start
    if category == "prescription" and "DOSAGE" in types:  # "amlodipine 5 mg once daily"
        for e in ents:
            if e.type == "MEDICATION" and not _negated(sent.text, e.start - sent.start):
                return e.start - sent.start
    return None


def assign_dates(triggers: dict[str, int], exprs: list[TemporalExpression]) -> dict[str, TemporalExpression]:
    """Give each date expression to exactly one event in the sentence.

    In clinical English the date usually follows its verb ("admitted on ...", "performed on
    ..."), so an expression belongs to the nearest trigger *before* it; if no trigger precedes
    it, to the nearest one after it. Each event then takes the closest expression it owns.
    `triggers` and expression offsets must use the same coordinate system.
    """
    owned: dict[str, list[TemporalExpression]] = {}
    for t in exprs:
        if t.kind not in ("absolute", "relative") or not triggers:
            continue
        before = [(p, c) for c, p in triggers.items() if p <= t.start]
        owner = max(before)[1] if before else min((p, c) for c, p in triggers.items())[1]
        owned.setdefault(owner, []).append(t)
    return {c: min(ts, key=lambda t: abs(t.start - triggers[c])) for c, ts in owned.items()}


def _apply_date(ev: ExtractedEvent, expr: TemporalExpression | None, ctx: DocumentContext) -> None:
    if expr is None:
        if ctx.reference_date and ev.event_type in {"consultation", "prescription", "lab_test"}:
            # The document's own header date, not a date stated in this sentence → uncertain.
            ev.event_date = ev.event_date_end = ctx.reference_date
            ev.date_precision = "day"
            ev.date_source = "document_header"
            ev.date_notes.append("date taken from the document header, not stated in the passage")
        return
    expr = copy_expr(expr)
    ev.date_text = expr.text
    if expr.kind == "relative" and expr.value is None:
        anchor_ev = None
        if expr.anchor == "previous_event":
            anchor_ev = ctx.last_dated()
        elif expr.anchor in ANCHOR_TO_CATEGORY:
            anchor_ev = ctx.last_of(ANCHOR_TO_CATEGORY[expr.anchor])
        if anchor_ev is not None and anchor_ev.event_date is not None:
            resolve_relative(expr, anchor_ev.event_date, anchor_ev.date_precision)
    if expr.value is not None:
        ev.event_date, ev.event_date_end, ev.date_precision = expr.value, expr.value_end, expr.precision
        ev.date_source = "explicit" if expr.kind == "absolute" else "relative"
    else:
        ev.date_source = "relative" if expr.kind == "relative" else "none"
        ev.date_notes.append("date expression present but could not be normalised")
    ev.date_notes.extend(expr.notes)


def _discharge_anchor(ev: ExtractedEvent, ctx: DocumentContext) -> None:
    """Discharge medications are dated by the discharge recorded in the same document."""
    dis = ctx.last_of("discharge")
    if dis is None:
        return
    ev.event_date, ev.event_date_end, ev.date_precision = dis.event_date, dis.event_date_end, dis.date_precision
    ev.date_source = "relative"
    ev.date_text = "discharge medications"
    ev.date_notes.append(f"dated by the discharge recorded in the same document ({dis.event_date})")


def _title(category: str, ents: list[Entity], planned: bool) -> str:
    label = CATEGORY_LABELS[category]
    names: list[str] = []
    for etype in TITLE_ENTITY[category]:
        for e in ents:
            if e.type == etype and e.text.lower() not in (n.lower() for n in names):
                names.append(e.text)
    title = f"{label}: {', '.join(names[:3])}" if names else label
    return f"{title} (planned/advised)" if planned else title


def extract_events_from_page(
    text: str,
    page: int,
    entities: list[Entity],
    temporal: list[TemporalExpression],
    ctx: DocumentContext,
) -> list[ExtractedEvent]:
    events: list[ExtractedEvent] = []
    for sent in split_sentences(text):
        if HEADING.match(sent.text) and not re.search(r"\d", sent.text):
            continue  # section headings like "DISCHARGE SUMMARY"
        ents = entities_in(entities, sent)
        exprs = [t for t in temporal if t.start >= sent.start and t.end <= sent.end]
        found = {c: p for c in TRIGGERS if (p := _find_trigger(c, sent, ents)) is not None}
        if "follow_up" in found:
            # "next visit" describes the follow-up itself; tests named in a follow-up plan
            # ("follow-up in 3 months with repeat HbA1c") have not happened yet.
            found.pop("consultation", None)
            found.pop("lab_test", None)
        dates = assign_dates({c: sent.start + p for c, p in found.items()}, exprs)
        for category, pos in found.items():
            planned = category in ("procedure", "lab_test") and bool(PLANNED.search(sent.text))
            scored = [e.confidence for e in ents if e.confidence is not None and e.type not in ("DATE", "DURATION")]
            ev = ExtractedEvent(
                event_type=category,
                title=_title(category, ents, planned),
                description=sent.text[:1000],
                page=page,
                source_text=sent.text,
                source_start=sent.start,
                source_end=sent.end,
                entities=ents,
                confidence=round(sum(scored) / len(scored), 4) if scored else None,
                method="rules+biobert" if scored else "rules+lexicon",
            )
            if category == "prescription" and DISCHARGE_MEDS.match(sent.text) and category not in dates:
                _discharge_anchor(ev, ctx)
            elif not planned or category in dates:
                _apply_date(ev, dates.get(category), ctx)
            for m in CUE_RE.finditer(sent.text):
                word = m.group(1).lower()
                anchor = m.group(2).lower()
                anchor_cat = ANCHOR_TO_CATEGORY.get(anchor, "admission")
                if anchor_cat == category:
                    continue
                rel = "DURING" if word == "during" else ("AFTER" if word in {"after", "following", "post", "since"} else "BEFORE")
                ev.cues.append(RelationCue(rel, anchor_cat, m.group(0)))
            events.append(ev)
            ctx.events.append(ev)
    return events
