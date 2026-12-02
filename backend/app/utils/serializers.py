from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Document, Event, Patient
from app.schemas import DocumentOut, EntityOut, EventOut, PatientOut
from app.services.processing import latest_job


def event_out(ev: Event) -> EventOut:
    out = EventOut.model_validate(ev)
    out.document_filename = ev.document.filename if ev.document else None
    out.entities = [EntityOut.model_validate(e) for e in sorted(ev.entities, key=lambda e: e.start_position)]
    return out


def document_out(db: Session, doc: Document) -> DocumentOut:
    out = DocumentOut.model_validate(doc)
    out.patient_code = doc.patient.internal_patient_code if doc.patient else None
    if doc.processing_status == "failed":
        job = latest_job(db, doc.id)
        out.error_message = job.error_message if job else None
    return out


def patient_out(db: Session, p: Patient) -> PatientOut:
    out = PatientOut.model_validate(p)
    out.document_count = db.scalar(select(func.count(Document.id)).where(Document.patient_id == p.id)) or 0
    out.event_count = db.scalar(select(func.count(Event.id)).where(Event.patient_id == p.id)) or 0
    return out
