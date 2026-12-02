from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Document, Event, ExtractedEntity, User
from app.models.document import ProcessingStatus
from app.schemas import DocumentDetail, DocumentOut, EntityOut, JobStatus, PageOut, UploadResult
from app.security.audit import audit
from app.security.deps import (
    accessible_patient_ids_query,
    get_current_user,
    get_document_or_404,
    get_patient_or_404,
)
from app.services.processing import enqueue, latest_job, run_job
from app.services.storage import delete_file, load_decrypted, save_encrypted
from app.services.text_extraction import ExtractionError, detect_type
from app.utils.serializers import document_out

router = APIRouter(prefix="/api/documents", tags=["documents"])

MAX_FILES_PER_UPLOAD = 20
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
}


def _safe_name(name: str) -> str:
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    return "".join(c for c in base if c.isalnum() or c in "._- ()")[:200] or "document"


@router.post("/upload", response_model=UploadResult, status_code=201)
async def upload(
    request: Request,
    background: BackgroundTasks,
    patient_id: int = Form(...),
    auto_process: bool = Form(True),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    patient = get_patient_or_404(db, user, patient_id)
    if len(files) > MAX_FILES_PER_UPLOAD:
        raise HTTPException(400, f"At most {MAX_FILES_PER_UPLOAD} files per upload")
    limit = get_settings().max_upload_mb * 1024 * 1024
    uploaded, rejected = [], []
    for f in files:
        name = _safe_name(f.filename or "")
        data = await f.read(limit + 1)
        if len(data) > limit:
            rejected.append({"filename": name, "reason": f"File exceeds {get_settings().max_upload_mb} MB"})
            continue
        if not data:
            rejected.append({"filename": name, "reason": "File is empty"})
            continue
        try:
            ftype = detect_type(name, data)
        except ExtractionError as exc:
            rejected.append({"filename": name, "reason": str(exc)})
            continue
        path, digest = save_encrypted(data, patient.id)
        doc = Document(
            patient_id=patient.id, filename=name, file_type=ftype, storage_path=path,
            size_bytes=len(data), sha256=digest, uploaded_by=user.id,
        )
        db.add(doc)
        db.commit()
        audit(db, user, "document.upload", "document", doc.id, request, details=f"patient={patient.id}")
        if auto_process:
            job = enqueue(db, doc)
            background.add_task(run_job, job.id)
        uploaded.append(document_out(db, doc))
    return UploadResult(uploaded=uploaded, rejected=rejected)


@router.get("", response_model=list[DocumentOut])
def list_documents(
    patient_id: int | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Document).where(Document.patient_id.in_(accessible_patient_ids_query(user)))
    if patient_id is not None:
        stmt = stmt.where(Document.patient_id == patient_id)
    if status:
        stmt = stmt.where(Document.processing_status == status)
    return [document_out(db, d) for d in db.scalars(stmt.order_by(Document.created_at.desc()).limit(500))]


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc = get_document_or_404(db, user, document_id)
    audit(db, user, "document.view", "document", doc.id, request)
    ents = db.scalars(
        select(ExtractedEntity).where(ExtractedEntity.document_id == doc.id)
        .order_by(ExtractedEntity.page_number, ExtractedEntity.start_position)
    )
    base = document_out(db, doc)
    return DocumentDetail(
        **base.model_dump(),
        pages=[PageOut.model_validate(p) for p in doc.pages],
        entities=[EntityOut.model_validate(e) for e in ents],
        event_count=db.scalar(select(func.count(Event.id)).where(Event.document_id == doc.id)) or 0,
    )


@router.get("/{document_id}/file")
def download_document(document_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Restricted download: authorised users only, decrypted on the fly, audited."""
    doc = get_document_or_404(db, user, document_id)
    data = load_decrypted(doc.storage_path)
    audit(db, user, "document.download", "document", doc.id, request)
    return Response(
        data,
        media_type=CONTENT_TYPES[doc.file_type],
        headers={
            "Content-Disposition": f'inline; filename="{doc.filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc = get_document_or_404(db, user, document_id)
    patient_id, path = doc.patient_id, doc.storage_path
    db.delete(doc)
    db.commit()
    delete_file(path)
    from app.services.analysis import analyze_patient

    analyze_patient(db, patient_id)
    audit(db, user, "document.delete", "document", document_id, request)


@router.post("/{document_id}/process", response_model=JobStatus, status_code=202)
def process(document_id: int, request: Request, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc = get_document_or_404(db, user, document_id)
    if doc.processing_status in (ProcessingStatus.QUEUED, ProcessingStatus.PROCESSING):
        raise HTTPException(409, "Document is already being processed")
    job = enqueue(db, doc)
    background.add_task(run_job, job.id)
    audit(db, user, "document.process", "document", doc.id, request)
    return _status(db, doc)


@router.get("/{document_id}/status", response_model=JobStatus)
def status(document_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _status(db, get_document_or_404(db, user, document_id))


def _status(db: Session, doc: Document) -> JobStatus:
    job = latest_job(db, doc.id)
    return JobStatus(
        document_id=doc.id,
        processing_status=doc.processing_status,
        job_id=job.id if job else None,
        job_status=job.status if job else None,
        error_message=job.error_message if job else None,
        started_at=job.started_at if job else None,
        completed_at=job.completed_at if job else None,
    )
