"""Authentication and authorization dependencies."""
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Document, Event, Patient, PatientAccess, Role, User
from app.security.sessions import get_session_user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(get_settings().session_cookie_name)
    user = get_session_user(db, token)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator role required")
    return user


def accessible_patient_ids_query(user: User):
    """SELECT of patient ids the user may see (admins: all)."""
    q = select(Patient.id)
    if user.role == Role.ADMIN:
        return q
    granted = select(PatientAccess.patient_id).where(PatientAccess.user_id == user.id)
    return q.where(or_(Patient.created_by == user.id, Patient.id.in_(granted)))


def can_access_patient(db: Session, user: User, patient_id: int) -> bool:
    return db.scalar(accessible_patient_ids_query(user).where(Patient.id == patient_id)) is not None


def get_patient_or_404(db: Session, user: User, patient_id: int) -> Patient:
    # 404 (not 403) for inaccessible records so ids cannot be probed.
    patient = db.get(Patient, patient_id)
    if patient is None or not can_access_patient(db, user, patient_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")
    return patient


def get_document_or_404(db: Session, user: User, document_id: int) -> Document:
    doc = db.get(Document, document_id)
    if doc is None or not can_access_patient(db, user, doc.patient_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return doc


def get_event_or_404(db: Session, user: User, event_id: int) -> Event:
    ev = db.get(Event, event_id)
    if ev is None or not can_access_patient(db, user, ev.patient_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    return ev
