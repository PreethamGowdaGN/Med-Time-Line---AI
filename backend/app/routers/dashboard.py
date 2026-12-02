from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Document, Event, Patient, User
from app.models.document import ProcessingStatus
from app.nlp.biobert_model import model_status
from app.schemas import DashboardStats
from app.security.deps import accessible_patient_ids_query, get_current_user
from app.utils.serializers import document_out, patient_out

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardStats)
def dashboard(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    allowed = accessible_patient_ids_query(user)
    docs = Document.patient_id.in_(allowed)
    evs = Event.patient_id.in_(allowed)
    by_type = dict(db.execute(select(Event.event_type, func.count(Event.id)).where(evs).group_by(Event.event_type)).all())
    return DashboardStats(
        total_documents=db.scalar(select(func.count(Document.id)).where(docs)) or 0,
        total_events=db.scalar(select(func.count(Event.id)).where(evs)) or 0,
        documents_awaiting_processing=db.scalar(
            select(func.count(Document.id)).where(
                docs,
                Document.processing_status.in_([ProcessingStatus.UPLOADED, ProcessingStatus.QUEUED, ProcessingStatus.PROCESSING]),
            )
        ) or 0,
        events_requiring_verification=db.scalar(select(func.count(Event.id)).where(evs, Event.verification_status == "pending")) or 0,
        events_by_type=by_type,
        recent_documents=[document_out(db, d) for d in db.scalars(select(Document).where(docs).order_by(Document.created_at.desc()).limit(6))],
        recent_patients=[patient_out(db, p) for p in db.scalars(select(Patient).where(Patient.id.in_(allowed)).order_by(Patient.created_at.desc()).limit(6))],
    )


@router.get("/nlp/status")
def nlp_status(_: User = Depends(get_current_user)):
    return model_status()
