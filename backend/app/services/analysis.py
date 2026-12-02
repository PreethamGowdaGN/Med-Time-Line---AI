"""Patient-level analysis: temporal relationships, duplicate candidates and conflicts."""
from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import DuplicateCandidate, Event, TemporalRelationship
from app.models.event import VerificationStatus
from app.nlp.duplicate_detection import find_duplicate_candidates
from app.nlp.temporal_reasoning import Conflict, Relation, build_relationships, detect_conflicts


def active_events(db: Session, patient_id: int) -> list[Event]:
    return list(
        db.scalars(
            select(Event).where(
                Event.patient_id == patient_id,
                Event.verification_status != VerificationStatus.REJECTED,
                Event.duplicate_of_id.is_(None),
            )
        )
    )


def analyze_patient(db: Session, patient_id: int) -> None:
    """Recompute relationships and duplicate candidates. Reviewed duplicate decisions are kept."""
    events = active_events(db, patient_id)

    db.execute(delete(TemporalRelationship).where(TemporalRelationship.patient_id == patient_id))
    for r in build_relationships(events):
        db.add(
            TemporalRelationship(
                patient_id=patient_id,
                source_event_id=r.source_id,
                target_event_id=r.target_id,
                relationship_type=r.relation,
                confidence=r.confidence,
                method=r.method,
                evidence=r.evidence,
            )
        )

    reviewed = {
        frozenset((d.event_a_id, d.event_b_id))
        for d in db.scalars(
            select(DuplicateCandidate).where(
                DuplicateCandidate.patient_id == patient_id, DuplicateCandidate.status != "pending"
            )
        )
    }
    db.execute(
        delete(DuplicateCandidate).where(
            DuplicateCandidate.patient_id == patient_id, DuplicateCandidate.status == "pending"
        )
    )
    for c in find_duplicate_candidates(events):
        if frozenset((c.event_a_id, c.event_b_id)) in reviewed:
            continue
        db.add(
            DuplicateCandidate(
                patient_id=patient_id,
                event_a_id=c.event_a_id,
                event_b_id=c.event_b_id,
                similarity=c.similarity,
                method=c.method,
                date_conflict=c.date_conflict,
            )
        )
    db.commit()


def patient_conflicts(db: Session, patient_id: int, events: list[Event] | None = None) -> list[Conflict]:
    events = events if events is not None else active_events(db, patient_id)
    rels = [
        Relation(r.source_event_id, r.target_event_id, r.relationship_type, r.method, r.evidence, r.confidence)
        for r in db.scalars(select(TemporalRelationship).where(TemporalRelationship.patient_id == patient_id))
    ]
    dups = [
        (d.event_a_id, d.event_b_id, d.date_conflict)
        for d in db.scalars(
            select(DuplicateCandidate).where(
                DuplicateCandidate.patient_id == patient_id, DuplicateCandidate.status != "rejected"
            )
        )
    ]
    return detect_conflicts(events, rels, dups)
