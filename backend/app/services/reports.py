"""CSV and source-linked PDF report generation."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import get_settings
from app.nlp.event_extraction import CATEGORY_LABELS
from app.nlp.summarizer import DISCLAIMER, date_display

CSV_FIELDS = [
    "event_id", "event_type", "title", "event_date", "event_date_end", "date_precision", "date_text",
    "date_source", "verification_status", "confidence", "extraction_method", "document_id",
    "document_filename", "source_page", "source_start", "source_end", "source_text", "uncertain_date", "conflicts",
]


def events_csv(items) -> bytes:
    """items: list of TimelineItem (dated first, then undated)."""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS)
    w.writeheader()
    for it in items:
        e = it.event
        row = {
            "event_id": e.id, "event_type": e.event_type, "title": e.title,
            "event_date": e.event_date.isoformat() if e.event_date else "",
            "event_date_end": e.event_date_end.isoformat() if e.event_date_end else "",
            "date_precision": e.date_precision, "date_text": e.date_text or "", "date_source": e.date_source,
            "verification_status": e.verification_status,
            "confidence": "" if e.confidence is None else f"{e.confidence:.4f}",
            "extraction_method": e.extraction_method, "document_id": e.document_id,
            "document_filename": e.document.filename if e.document else "", "source_page": e.source_page,
            "source_start": e.source_start, "source_end": e.source_end, "source_text": e.source_text,
            "uncertain_date": "yes" if it.uncertain_date else "no", "conflicts": " | ".join(it.conflicts),
        }
        # Neutralise spreadsheet formula injection.
        for k, v in row.items():
            if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
                row[k] = "'" + v
        w.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def timeline_pdf(patient_code: str, is_synthetic: bool, dated, undated, summary: dict, user_name: str) -> bytes:
    base = get_settings().public_app_url.rstrip("/")
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"MedTimeline report {patient_code}")
    ss = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=ss["BodyText"], fontSize=8.5, leading=11)
    quote = ParagraphStyle("quote", parent=small, textColor=colors.HexColor("#334155"), leftIndent=4)
    warn = ParagraphStyle("warn", parent=small, textColor=colors.HexColor("#92400e"))
    story = [
        Paragraph("MedTimeline AI — Source-linked patient timeline", ss["Title"]),
        Paragraph(f"Patient: <b>{escape(patient_code)}</b>{' (SYNTHETIC DATA)' if is_synthetic else ''}", ss["BodyText"]),
        Paragraph(f"Generated {datetime.now(timezone.utc):%d %b %Y %H:%M} UTC by {escape(user_name)}", small),
        Spacer(1, 4),
        Paragraph(escape(DISCLAIMER), warn),
        Spacer(1, 8),
    ]

    def rows(items):
        data = [["Date", "Event", "Source passage"]]
        for it in items:
            e = it.event
            link = f"{base}/documents/{e.document_id}?page={e.source_page}&event={e.id}"
            meta = (f"{escape(CATEGORY_LABELS.get(e.event_type, e.event_type))} · {escape(e.verification_status)}"
                    f" · conf. {'n/a' if e.confidence is None else f'{e.confidence:.2f}'}")
            notes = "".join(f"<br/><font color='#92400e'>⚠ {escape(r)}</font>" for r in it.uncertainty_reasons)
            notes += "".join(f"<br/><font color='#b91c1c'>Conflict: {escape(c)}</font>" for c in it.conflicts)
            src = (f"“{escape(e.source_text[:600])}”<br/>"
                   f"<link href='{escape(link)}' color='blue'>{escape(e.document.filename if e.document else '')}, p.{e.source_page}</link>")
            data.append([Paragraph(escape(date_display(e)), small), Paragraph(f"<b>{escape(e.title)}</b><br/>{meta}{notes}", small), Paragraph(src, quote)])
        t = Table(data, colWidths=[26 * mm, 62 * mm, 90 * mm], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0ecff")),
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
        ]))
        return t

    story.append(Paragraph("Chronological timeline", ss["Heading2"]))
    story.append(rows(dated) if dated else Paragraph("No dated events.", small))
    story.append(Spacer(1, 8))
    story.append(Paragraph("Events without a reliable date", ss["Heading2"]))
    story.append(Paragraph("These events are listed separately; no date has been assigned to them.", small))
    story.append(rows(undated) if undated else Paragraph("None.", small))
    story.append(Spacer(1, 8))
    story.append(Paragraph("Medical history summary (verified events)", ss["Heading2"]))
    for sec in summary["sections"]:
        story.append(Paragraph(f"<b>{escape(sec['label'])}</b>", small))
        if not sec["items"]:
            story.append(Paragraph("— none recorded", small))
        for line in sec["items"]:
            story.append(Paragraph(f"• {escape(line.date_display)} — {escape(line.title)} <font color='#64748b'>({escape(line.document)}, p.{line.page})</font>", small))
    if summary["events_excluded_unverified"]:
        story.append(Paragraph(f"{summary['events_excluded_unverified']} unverified event(s) are not included in the summary.", warn))
    doc.build(story)
    return buf.getvalue()
