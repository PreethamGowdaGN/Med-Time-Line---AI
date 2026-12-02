import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Role, User
from app.schemas import LoginIn, RegisterIn, UserOut
from app.security.audit import audit
from app.security.deps import get_current_user
from app.security.passwords import hash_password, needs_rehash, verify_password
from app.security.sessions import create_session, destroy_session

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Simple per-IP login throttle (per process). Use a shared store (Redis) when scaling out.
_ATTEMPTS: dict[str, deque] = defaultdict(deque)
_WINDOW, _MAX_ATTEMPTS = 300, 10


def _throttle(ip: str) -> None:
    now = time.monotonic()
    q = _ATTEMPTS[ip]
    while q and now - q[0] > _WINDOW:
        q.popleft()
    if len(q) >= _MAX_ATTEMPTS:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts. Try again later.")
    q.append(now)


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    first_user = (db.scalar(select(func.count(User.id))) or 0) == 0
    if not first_user and not get_settings().allow_registration:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Registration is disabled. Ask an administrator.")
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(
        name=body.name.strip(),
        email=email,
        password_hash=hash_password(body.password),
        role=Role.ADMIN if first_user else Role.PROFESSIONAL,
    )
    db.add(user)
    db.commit()
    audit(db, user, "user.register", "user", user.id, request, details=f"role={user.role}")
    create_session(db, user, request, response)
    return user


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    _throttle(request.client.host if request.client else "unknown")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        audit(db, user, "auth.login_failed", "user", user.id if user else None, request)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
        db.commit()
    create_session(db, user, request, response)
    audit(db, user, "auth.login", "user", user.id, request)
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    destroy_session(db, request.cookies.get(get_settings().session_cookie_name), response)
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
