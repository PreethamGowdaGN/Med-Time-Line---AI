import calendar
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import DuplicateCandidate, Event, User
from app.models.event import VerificationStatus
from app.schemas import DuplicateOut, DuplicateReviewIn, EventOut, EventUpdate, VerifyIn
from app.security.audit import audit
from app.security.deps import (
    accessible_patient_ids_query,
    get_current_user,
    get_event_or_404,
    get_patient_or_404,
)
from app.services.analysis import analyze_patient
from app.utils.serializers import event_out

router = APIRouter(tags=["events"])


@router.get("/api/patients/{patient_id}/events", response_model=list[EventOut])
def patient_events(
    patient_id: int,
    event_type: str | None = None,
    verification_status: str | None = None,
    document_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    get_patient_or_404(db, user, patient_id)
    stmt = select(Event).where(Event.patient_id == patient_id)
    if event_type:
        stmt = stmt.where(Event.event_type == event_type)
    if verification_status:
        stmt = stmt.where(Event.verification_status == verification_status)
    if document_id:
        stmt = stmt.where(Event.document_id == document_id)
    stmt = stmt.order_by(Event.document_id, Event.source_page, Event.source_start)
    return [event_out(e) for e in db.scalars(stmt)]


@router.get("/api/events", response_model=list[EventOut])
def event_queue(
    verification_status: str = "pending",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Verification queue across all patients the user can access."""
    stmt = (
        select(Event)
        .where(Event.patient_id.in_(accessible_patient_ids_query(user)), Event.verification_status == verification_status)
        .order_by(Event.created_at.desc())
        .limit(300)
    )
    return [event_out(e) for e in db.scalars(stmt)]


@router.get("/api/events/{event_id}", response_model=EventOut)
def get_event(event_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return event_out(get_event_or_404(db, user, event_id))


def _interval(d: date, precision: str) -> tuple[date, date]:
    if precision == "month":
        return d.replace(day=1), d.replace(day=calendar.monthrange(d.year, d.month)[1])
    if precision == "year":
        return date(d.year, 1, 1), date(d.year, 12, 31)
    return d, d


@router.put("/api/events/{event_id}", response_model=EventOut)
def update_event(event_id: int, body: EventUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ev = get_event_or_404(db, user, event_id)
    changes = body.model_dump(exclude_unset=True)
    for field in ("event_type", "title", "description"):
        if field in changes and changes[field] is not None:
            setattr(ev, field, changes[field])
    if body.clear_date or body.date_precision == "unknown":
        ev.event_date = ev.event_date_end = None
        ev.date_precision, ev.date_source = "unknown", "manual"
    elif body.event_date is not None:
        precision = body.date_precision or "day"
        start, end = _interval(body.event_date, precision)
        if body.event_date_end is not None:
            if body.event_date_end < start:
                raise HTTPException(422, "event_date_end is before event_date")
            end = body.event_date_end
        ev.event_date, ev.event_date_end, ev.date_precision, ev.date_source = start, end, precision, "manual"
    ev.verification_status = VerificationStatus.CORRECTED
    ev.verified_by, ev.verified_at = user.id, datetime.now(timezone.utc)
    db.commit()
    analyze_patient(db, ev.patient_id)
    audit(db, user, "event.correct", "event", ev.id, request, details=",".join(sorted(changes)))
    db.refresh(ev)
    return event_out(ev)


@router.post("/api/events/{event_id}/verify", response_model=EventOut)
def verify_event(event_id: int, body: VerifyIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ev = get_event_or_404(db, user, event_id)
    ev.verification_status = body.status
    ev.verified_by = user.id if body.status != "pending" else None
    ev.verified_at = datetime.now(timezone.utc) if body.status != "pending" else None
    db.commit()
    analyze_patient(db, ev.patient_id)  # rejected events leave the timeline/graph
    audit(db, user, f"event.{body.status}", "event", ev.id, request)
    db.refresh(ev)
    return event_out(ev)


@router.get("/api/patients/{patient_id}/duplicates", response_model=list[DuplicateOut])
def list_duplicates(patient_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    get_patient_or_404(db, user, patient_id)
    rows = db.scalars(select(DuplicateCandidate).where(DuplicateCandidate.patient_id == patient_id).order_by(DuplicateCandidate.similarity.desc()))
    return [DuplicateOut.model_validate(d, from_attributes=True) for d in rows]


@router.post("/api/duplicates/{candidate_id}/review", response_model=DuplicateOut)
def review_duplicate(candidate_id: int, body: DuplicateReviewIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cand = db.get(DuplicateCandidate, candidate_id)
    if cand is None:
        raise HTTPException(404, "Candidate not found")
    get_patient_or_404(db, user, cand.patient_id)
    cand.status, cand.reviewed_by = body.status, user.id
    a, b = db.get(Event, cand.event_a_id), db.get(Event, cand.event_b_id)
    if body.status == "confirmed":
        # Keep the lower id as the primary record; the other is linked, never deleted.
        primary, dup = (a, b) if a.id < b.id else (b, a)
        dup.duplicate_of_id = primary.id
    else:
        for ev in (a, b):
            other = b if ev is a else a
            if ev.duplicate_of_id == other.id:
                ev.duplicate_of_id = None
    db.commit()
    analyze_patient(db, cand.patient_id)
    audit(db, user, f"duplicate.{body.status}", "duplicate_candidate", cand.id, request)
    cand = db.get(DuplicateCandidate, candidate_id)
    return DuplicateOut.model_validate(cand, from_attributes=True)


@router.get("/api/events/search/all", response_model=list[EventOut])
def search_events(q: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    like = f"%{q}%"
    stmt = (
        select(Event)
        .where(Event.patient_id.in_(accessible_patient_ids_query(user)), or_(Event.title.ilike(like), Event.description.ilike(like)))
        .limit(100)
    )
    return [event_out(e) for e in db.scalars(stmt)]
