from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import DuplicateCandidate, TemporalRelationship, User
from app.models.event import VerificationStatus
from app.nlp.timeline_generator import generate_timeline
from app.schemas import ConflictOut, DuplicateOut, GraphEdge, GraphNode, GraphOut, TimelineItemOut, TimelineOut
from app.security.audit import audit
from app.security.deps import get_current_user, get_patient_or_404
from app.services.analysis import active_events, patient_conflicts
from app.utils.serializers import event_out

router = APIRouter(prefix="/api/patients", tags=["timeline"])


@router.get("/{patient_id}/timeline", response_model=TimelineOut)
def timeline(
    patient_id: int,
    request: Request,
    order: Literal["oldest", "newest"] = "oldest",
    event_type: str | None = None,
    q: str | None = None,
    verified_only: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    patient = get_patient_or_404(db, user, patient_id)
    events = active_events(db, patient_id)
    conflicts = patient_conflicts(db, patient_id, events)
    shown = events
    if event_type:
        shown = [e for e in shown if e.event_type == event_type]
    if q:
        ql = q.lower()
        shown = [e for e in shown if ql in e.title.lower() or ql in e.description.lower()]
    if verified_only:
        shown = [e for e in shown if e.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.CORRECTED)]
    dated, undated = generate_timeline(shown, conflicts, newest_first=order == "newest")
    audit(db, user, "timeline.view", "patient", patient_id, request)

    def conv(item):
        return TimelineItemOut(event=event_out(item.event), uncertain_date=item.uncertain_date,
                               uncertainty_reasons=item.uncertainty_reasons, conflicts=item.conflicts)

    return TimelineOut(
        patient_id=patient.id,
        patient_code=patient.internal_patient_code,
        order=order,
        dated=[conv(i) for i in dated],
        undated=[conv(i) for i in undated],
        conflicts=[ConflictOut(**c.__dict__) for c in conflicts],
    )


@router.get("/{patient_id}/relationships", response_model=GraphOut)
def relationships(patient_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    get_patient_or_404(db, user, patient_id)
    events = active_events(db, patient_id)
    ids = {e.id for e in events}
    rels = [r for r in db.scalars(select(TemporalRelationship).where(TemporalRelationship.patient_id == patient_id))
            if r.source_event_id in ids and r.target_event_id in ids]
    dups = db.scalars(select(DuplicateCandidate).where(DuplicateCandidate.patient_id == patient_id))
    audit(db, user, "relationships.view", "patient", patient_id, request)
    return GraphOut(
        nodes=[
            GraphNode(id=e.id, title=e.title, event_type=e.event_type, event_date=e.event_date,
                      date_precision=e.date_precision, verification_status=e.verification_status,
                      document_filename=e.document.filename if e.document else None)
            for e in events
        ],
        edges=[
            GraphEdge(id=r.id, source=r.source_event_id, target=r.target_event_id, relationship_type=r.relationship_type,
                      method=r.method, evidence=r.evidence, confidence=r.confidence)
            for r in rels
        ],
        duplicates=[DuplicateOut.model_validate(d, from_attributes=True) for d in dups],
        conflicts=[ConflictOut(**c.__dict__) for c in patient_conflicts(db, patient_id, events)],
    )

