"""Stage 4 — temporal expression extraction and normalisation.

Finds exact dates, month-year and year mentions, relative expressions ("3 days later",
"two weeks after admission", "in 6 weeks"), durations ("for 5 days") and before/after cues.
A value is only produced when the text itself, or a stated anchor, supports it. Missing
dates are never invented: an unresolvable relative expression keeps value=None.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

import dateparser
from dateutil.relativedelta import relativedelta

from app.config import get_settings

MONTHS = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
NUM_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30, "few": None, "several": None,
}
NUM = r"(?:\d{1,3}|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fourteen|fifteen|twenty|thirty|few|several)"
UNIT = r"(?:day|week|month|year)s?"
ANCHOR_WORDS = (
    r"(?:admission|discharge|surgery|procedure|operation|angiography|angioplasty|"
    r"consultation|visit|diagnosis|presentation|the\s+procedure|the\s+surgery)"
)

# Order matters: longer / more specific patterns first. Overlaps are resolved by position.
_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("iso", re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")),
    ("numeric", re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})\b")),
    ("day_month_year", re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?[\s\-]+(?:of\s+)?({MONTHS})\.?,?[\s\-]+(\d{{4}})\b", re.I)),
    ("month_day_year", re.compile(rf"\b({MONTHS})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.I)),
    ("month_year", re.compile(rf"\b({MONTHS})\.?,?[\s\-]+(\d{{4}})\b", re.I)),
    ("numeric_month_year", re.compile(r"(?<![\d/.\-])(0?[1-9]|1[0-2])/(\d{4})\b")),
    ("year", re.compile(r"\b(?:in|since|from|during|until|till|by|year|circa|around)\s+((?:19[5-9]\d|20[0-4]\d))\b", re.I)),
    ("relative_anchor", re.compile(rf"\b({NUM})\s+({UNIT})\s+(after|following|post|before|prior\s+to)\s+(?:the\s+)?({ANCHOR_WORDS})\b", re.I)),
    ("relative_prev", re.compile(rf"\b({NUM})\s+({UNIT})\s+(later|after\s+that|afterwards|subsequently|earlier|before\s+that)\b", re.I)),
    ("relative_ago", re.compile(rf"\b({NUM})\s+({UNIT})\s+(ago|back)\b", re.I)),
    ("relative_future", re.compile(rf"\b(?:in|after)\s+({NUM})\s+({UNIT})\b(?!\s+(?:of|after|following|post|before|prior))", re.I)),
    ("relative_word", re.compile(r"\b(yesterday|today|tomorrow|the\s+next\s+day|the\s+following\s+day|the\s+previous\s+day|next\s+(?:week|month|year)|last\s+(?:week|month|year))\b", re.I)),
    ("duration", re.compile(rf"\b(?:for|x|×)\s*({NUM})\s+({UNIT})\b", re.I)),
]

# Cues that mark a document's own reference date ("Date of visit: 12/03/2024").
HEADER_DATE_CUE = re.compile(
    r"\b(date(?:\s+of\s+(?:visit|consultation|report|service|examination|collection))?|visit\s+date|report\s+date|consultation\s+date)\s*[:\-]",
    re.I,
)


@dataclass
class TemporalExpression:
    text: str
    start: int
    end: int
    kind: str  # absolute | relative | duration
    pattern: str
    value: date | None = None  # start of the interval the expression denotes
    value_end: date | None = None  # end of interval (same as value for day precision)
    precision: str = "unknown"  # day | month | year | unknown
    # For relative expressions:
    amount: int | None = None
    unit: str | None = None
    direction: int = 0  # +1 after/later/future, -1 before/ago/earlier
    anchor: str | None = None  # "document" | "previous_event" | event keyword (e.g. "admission")
    notes: list[str] = field(default_factory=list)


def _month_bounds(y: int, m: int) -> tuple[date, date]:
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def _parse_month(s: str) -> int:
    parsed = dateparser.parse(f"1 {s} 2000", languages=["en"])
    if parsed is None:
        raise ValueError(s)
    return parsed.month


def _to_int(word: str) -> int | None:
    w = word.lower()
    return int(w) if w.isdigit() else NUM_WORDS.get(w)


def _shift(d: date, amount: int, unit: str, direction: int) -> date:
    unit = unit.lower().rstrip("s")
    n = amount * direction
    if unit == "day":
        return d + timedelta(days=n)
    if unit == "week":
        return d + timedelta(weeks=n)
    if unit == "month":
        return d + relativedelta(months=n)
    return d + relativedelta(years=n)


def _absolute(kind: str, m: re.Match) -> tuple[date, date, str]:
    order = get_settings().date_order
    g = m.groups()
    if kind == "iso":
        d = date(int(g[0]), int(g[1]), int(g[2]))
        return d, d, "day"
    if kind == "numeric":
        a, b, y = int(g[0]), int(g[1]), int(g[2])
        if y < 100:
            y += 2000 if y < 50 else 1900
        day, month = (a, b) if order == "DMY" else (b, a)
        if month > 12 and day <= 12:  # unambiguous the other way round
            day, month = month, day
        d = date(y, month, day)
        return d, d, "day"
    if kind == "day_month_year":
        d = date(int(g[2]), _parse_month(g[1]), int(g[0]))
        return d, d, "day"
    if kind == "month_day_year":
        d = date(int(g[2]), _parse_month(g[0]), int(g[1]))
        return d, d, "day"
    if kind == "month_year":
        s, e = _month_bounds(int(g[1]), _parse_month(g[0]))
        return s, e, "month"
    if kind == "numeric_month_year":
        s, e = _month_bounds(int(g[1]), int(g[0]))
        return s, e, "month"
    if kind == "year":
        y = int(g[0])
        return date(y, 1, 1), date(y, 12, 31), "year"
    raise ValueError(kind)


def extract_temporal_expressions(text: str, reference_date: date | None = None) -> list[TemporalExpression]:
    """Return non-overlapping temporal expressions in text order.

    reference_date: the document's own date, used only for expressions anchored to the
    document ("3 days ago", "in 6 weeks", "yesterday"). Without it those stay unresolved.
    """
    found: list[TemporalExpression] = []
    taken: list[tuple[int, int]] = []

    def overlaps(s: int, e: int) -> bool:
        return any(s < te and e > ts for ts, te in taken)

    for kind, pat in _PATTERNS:
        for m in pat.finditer(text):
            s, e = m.start(), m.end()
            if kind == "year":  # keep only the year itself as the expression span
                s, e = m.start(1), m.end(1)
            if overlaps(s, e):
                continue
            expr = _build(kind, m, text[s:e], s, e, reference_date)
            taken.append((s, e))  # an invalid date still blocks sub-matches (e.g. "02/2024" in "31/02/2024")
            if expr is None:
                continue
            found.append(expr)
    found.sort(key=lambda x: x.start)
    return found


def _build(kind, m, span_text, s, e, ref) -> TemporalExpression | None:
    if kind in {"iso", "numeric", "day_month_year", "month_day_year", "month_year", "numeric_month_year", "year"}:
        try:
            v, ve, prec = _absolute(kind, m)
        except ValueError:
            return None  # impossible date such as 31/02/2024 — not a date
        return TemporalExpression(span_text, s, e, "absolute", kind, v, ve, prec)

    if kind == "duration":
        return TemporalExpression(span_text, s, e, "duration", kind, amount=_to_int(m.group(1)), unit=m.group(2).lower())

    expr = TemporalExpression(span_text, s, e, "relative", kind)
    if kind == "relative_anchor":
        expr.amount, expr.unit = _to_int(m.group(1)), m.group(2).lower()
        cue = m.group(3).lower()
        expr.direction = 1 if cue in {"after", "following", "post"} else -1
        expr.anchor = re.sub(r"^the\s+", "", m.group(4).lower())
    elif kind == "relative_prev":
        expr.amount, expr.unit = _to_int(m.group(1)), m.group(2).lower()
        cue = m.group(3).lower()
        expr.direction = -1 if cue in {"earlier", "before that"} else 1
        expr.anchor = "previous_event"
    elif kind == "relative_ago":
        expr.amount, expr.unit = _to_int(m.group(1)), m.group(2).lower()
        expr.direction, expr.anchor = -1, "document"
    elif kind == "relative_future":
        expr.amount, expr.unit = _to_int(m.group(1)), m.group(2).lower()
        expr.direction, expr.anchor = 1, "document"
    elif kind == "relative_word":
        w = re.sub(r"\s+", " ", m.group(1).lower())
        expr.anchor = "document"
        table = {
            "yesterday": (1, "day", -1), "today": (0, "day", 1), "tomorrow": (1, "day", 1),
            "the previous day": (1, "day", -1), "next week": (1, "week", 1),
            "next month": (1, "month", 1), "next year": (1, "year", 1),
            "last week": (1, "week", -1), "last month": (1, "month", -1), "last year": (1, "year", -1),
        }
        if w in {"the next day", "the following day"}:
            expr.amount, expr.unit, expr.direction, expr.anchor = 1, "day", 1, "previous_event"
        else:
            expr.amount, expr.unit, expr.direction = table[w]
    if expr.anchor == "document" and ref is not None:
        resolve_relative(expr, ref, "day")
    return expr


def resolve_relative(expr: TemporalExpression, anchor_date: date, anchor_precision: str) -> TemporalExpression:
    """Resolve a relative expression against an anchor date (in place).

    Arithmetic on an anchor that is itself only month/year precise keeps that coarser
    precision — "3 days after admission (March 2024)" is still only known to the month.
    'few'/'several' have no number, so they cannot be resolved.
    """
    if expr.amount is None or expr.unit is None or anchor_precision == "unknown":
        expr.notes.append("relative expression could not be resolved")
        return expr
    v = _shift(anchor_date, expr.amount, expr.unit, expr.direction)
    if anchor_precision == "day":
        expr.value, expr.value_end, expr.precision = v, v, "day"
    elif anchor_precision == "month":
        expr.value, expr.value_end = _month_bounds(v.year, v.month)
        expr.precision = "month"
    else:
        expr.value, expr.value_end, expr.precision = date(v.year, 1, 1), date(v.year, 12, 31), "year"
    expr.notes.append(f"resolved relative to {expr.anchor} ({anchor_date.isoformat()})")
    return expr


def find_document_date(text: str) -> date | None:
    """Return the document's reference date if exactly one distinct header date is present.

    Only exact (day-precision) dates directly following a header cue such as
    "Date of visit:" count. If several different header dates exist (e.g. a discharge summary
    with admission and discharge dates) the document has no single reference date.
    """
    candidates: set[date] = set()
    for line in text.split("\n")[:40]:  # headers live near the top
        cue = HEADER_DATE_CUE.search(line)
        if not cue:
            continue
        rest = line[cue.end():]
        for expr in extract_temporal_expressions(rest):
            if expr.kind == "absolute" and expr.precision == "day":
                candidates.add(expr.value)
                break
    return candidates.pop() if len(candidates) == 1 else None


def copy_expr(expr: TemporalExpression) -> TemporalExpression:
    return replace(expr, notes=list(expr.notes))
