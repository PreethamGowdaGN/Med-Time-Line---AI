from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Event, User
from app.nlp.summarizer import build_summary
from app.nlp.timeline_generator import generate_timeline
from app.security.audit import audit
from app.security.deps import get_current_user, get_patient_or_404
from app.services.analysis import active_events, patient_conflicts
from app.services.reports import events_csv, timeline_pdf

router = APIRouter(prefix="/api/patients", tags=["reports"])


@router.get("/{patient_id}/summary")
def summary(patient_id: int, request: Request, include_unverified: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    patient = get_patient_or_404(db, user, patient_id)
    events = list(db.scalars(select(Event).where(Event.patient_id == patient_id)))
    result = build_summary(events, include_unverified)
    audit(db, user, "summary.view", "patient", patient_id, request)
    result["patient_code"] = patient.internal_patient_code
    result["is_synthetic"] = patient.is_synthetic
    result["sections"] = [
        {**s, "items": [i.__dict__ for i in s["items"]]} for s in result["sections"]
    ]
    return result


@router.get("/{patient_id}/export")
def export(
    patient_id: int,
    request: Request,
    format: Literal["pdf", "csv"] = "pdf",
    verified_only: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    patient = get_patient_or_404(db, user, patient_id)
    events = active_events(db, patient_id)
    if verified_only:
        events = [e for e in events if e.verification_status in ("verified", "corrected")]
    dated, undated = generate_timeline(events, patient_conflicts(db, patient_id))
    audit(db, user, f"export.{format}", "patient", patient_id, request)
    fname = f"medtimeline_{patient.internal_patient_code}"
    if format == "csv":
        return Response(events_csv(dated + undated), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{fname}.csv"', "Cache-Control": "no-store"})
    all_events = list(db.scalars(select(Event).where(Event.patient_id == patient_id)))
    pdf = timeline_pdf(patient.internal_patient_code, patient.is_synthetic, dated, undated, build_summary(all_events), user.name)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{fname}.pdf"', "Cache-Control": "no-store"})
