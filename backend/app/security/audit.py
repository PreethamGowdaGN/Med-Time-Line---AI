import logging

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog, User

logger = logging.getLogger("medtimeline.audit")


def audit(
    db: Session,
    user: User | None,
    action: str,
    resource_type: str,
    resource_id: int | str | None = None,
    request: Request | None = None,
    details: str | None = None,
    commit: bool = True,
) -> None:
    """Record access to / changes of sensitive records. Never log document text here."""
    ip = request.client.host if request is not None and request.client else None
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            ip_address=ip,
            details=details,
        )
    )
    if commit:
        db.commit()
    logger.info("audit user=%s action=%s %s=%s", user.id if user else None, action, resource_type, resource_id)
