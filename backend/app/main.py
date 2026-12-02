import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text, update

from app.config import get_settings
from app.database import SessionLocal
from app.models import Document, ProcessingJob
from app.models.document import ProcessingStatus
from app.routers import auth, dashboard, documents, events, patients, reports, timeline, users

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("medtimeline")
settings = get_settings()

CSRF_HEADER = "x-requested-with"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _recover_interrupted_jobs() -> None:
    """Jobs that were running when the process stopped are marked failed so they can be re-run."""
    with SessionLocal() as db:
        stuck = [ProcessingStatus.QUEUED, ProcessingStatus.PROCESSING]
        db.execute(update(ProcessingJob).where(ProcessingJob.status.in_(stuck))
                   .values(status=ProcessingStatus.FAILED, error_message="Interrupted by a server restart. Re-run processing."))
        db.execute(update(Document).where(Document.processing_status.in_(stuck)).values(processing_status=ProcessingStatus.FAILED))
        db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.environment != "test" and os.environ.get("VERCEL") != "1":
        try:
            _recover_interrupted_jobs()
        except Exception:  # DB not migrated yet — readiness check will report it
            logger.exception("Could not recover interrupted jobs")
    if settings.environment == "production" and not settings.cookie_secure:
        logger.warning("COOKIE_SECURE is false in production — set it to true behind HTTPS")
    yield


app = FastAPI(
    title="MedTimeline AI API",
    description="Medical document event extraction and timeline reconstruction. "
    "Organises information from documents; it does not diagnose or recommend treatment.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Requested-With"],
)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # CSRF defence: state-changing API calls must carry a custom header, which a cross-site
    # form cannot set and a cross-origin script cannot send without passing CORS.
    if request.method not in SAFE_METHODS and request.url.path.startswith("/api/"):
        if request.headers.get(CSRF_HEADER) != "MedTimeline":
            return JSONResponse({"detail": "Missing X-Requested-With header"}, status_code=403)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    if settings.cookie_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


for r in (auth, users, patients, documents, events, timeline, reports, dashboard):
    app.include_router(r.router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def ready():
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "unavailable", "database": "down"}, status_code=503)
    return {"status": "ok", "database": "up", "nlp_mode": settings.nlp_mode}
