from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Document, Patient, User
from app.schemas import PatientCreate, PatientOut, PatientUpdate
from app.security.audit import audit
from app.security.deps import accessible_patient_ids_query, get_current_user, get_patient_or_404
from app.services.storage import delete_file
from app.utils.serializers import patient_out

router = APIRouter(prefix="/api/patients", tags=["patients"])


@router.post("", response_model=PatientOut, status_code=201)
def create_patient(body: PatientCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if db.scalar(select(Patient).where(Patient.internal_patient_code == body.internal_patient_code)):
        raise HTTPException(409, "A patient with this internal code already exists")
    p = Patient(**body.model_dump(), created_by=user.id)
    db.add(p)
    db.commit()
    audit(db, user, "patient.create", "patient", p.id, request)
    return patient_out(db, p)


@router.get("", response_model=list[PatientOut])
def list_patients(q: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Patient).where(Patient.id.in_(accessible_patient_ids_query(user))).order_by(Patient.created_at.desc())
    if q:
        stmt = stmt.where(Patient.internal_patient_code.ilike(f"%{q}%"))
    return [patient_out(db, p) for p in db.scalars(stmt.limit(500))]


@router.get("/{patient_id}", response_model=PatientOut)
def get_patient(patient_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = get_patient_or_404(db, user, patient_id)
    audit(db, user, "patient.view", "patient", p.id, request)
    return patient_out(db, p)


@router.put("/{patient_id}", response_model=PatientOut)
def update_patient(patient_id: int, body: PatientUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = get_patient_or_404(db, user, patient_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    audit(db, user, "patient.update", "patient", p.id, request)
    return patient_out(db, p)


@router.delete("/{patient_id}", status_code=204)
def delete_patient(patient_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = get_patient_or_404(db, user, patient_id)
    if not user.is_admin and p.created_by != user.id:
        raise HTTPException(403, "Only the creator or an administrator can delete this patient record")
    paths = list(db.scalars(select(Document.storage_path).where(Document.patient_id == p.id)))
    db.delete(p)
    db.commit()
    for path in paths:
        delete_file(path)
    audit(db, user, "patient.delete", "patient", patient_id, request, details=f"documents_deleted={len(paths)}")
