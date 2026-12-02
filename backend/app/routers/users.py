from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, PatientAccess, Role, User
from app.schemas import AccessGrantIn, UserAdminUpdate, UserOut
from app.security.audit import audit
from app.security.deps import get_patient_or_404, require_admin

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return list(db.scalars(select(User).order_by(User.created_at)))


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserAdminUpdate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    demoting_self = user.id == admin.id and (body.role == Role.PROFESSIONAL or body.is_active is False)
    if demoting_self:
        admins = db.scalar(select(func.count(User.id)).where(User.role == Role.ADMIN, User.is_active)) or 0
        if admins <= 1:
            raise HTTPException(400, "Cannot remove the last active administrator")
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    db.commit()
    audit(db, admin, "user.update", "user", user.id, request, details=body.model_dump_json(exclude_none=True))
    return user


@router.get("/patients/{patient_id}/access", response_model=list[UserOut])
def list_access(patient_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    get_patient_or_404(db, admin, patient_id)
    ids = select(PatientAccess.user_id).where(PatientAccess.patient_id == patient_id)
    return list(db.scalars(select(User).where(User.id.in_(ids))))


@router.post("/patients/{patient_id}/access", status_code=204)
def grant_access(patient_id: int, body: AccessGrantIn, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    get_patient_or_404(db, admin, patient_id)
    if db.get(User, body.user_id) is None:
        raise HTTPException(404, "User not found")
    exists = db.scalar(select(PatientAccess).where(PatientAccess.patient_id == patient_id, PatientAccess.user_id == body.user_id))
    if not exists:
        db.add(PatientAccess(patient_id=patient_id, user_id=body.user_id, granted_by=admin.id))
        db.commit()
        audit(db, admin, "patient.access_grant", "patient", patient_id, request, details=f"user={body.user_id}")


@router.delete("/patients/{patient_id}/access/{user_id}", status_code=204)
def revoke_access(patient_id: int, user_id: int, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    row = db.scalar(select(PatientAccess).where(PatientAccess.patient_id == patient_id, PatientAccess.user_id == user_id))
    if row:
        db.delete(row)
        db.commit()
        audit(db, admin, "patient.access_revoke", "patient", patient_id, request, details=f"user={user_id}")


@router.get("/audit-logs")
def audit_logs(limit: int = 100, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 500)))
    return [
        {
            "id": r.id, "user_id": r.user_id, "action": r.action, "resource_type": r.resource_type,
            "resource_id": r.resource_id, "ip_address": r.ip_address, "details": r.details, "created_at": r.created_at,
        }
        for r in rows
    ]
