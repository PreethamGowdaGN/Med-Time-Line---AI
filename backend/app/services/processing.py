"""Document processing pipeline (runs as a background job)."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Document, DocumentPage, Event, ExtractedEntity, ProcessingJob
from app.models.document import ProcessingStatus
from app.nlp.biobert_model import ModelUnavailable
from app.nlp.entity_extraction import extract_entities, extractor_label
from app.nlp.event_extraction import DocumentContext, extract_events_from_page
from app.nlp.temporal_extraction import extract_temporal_expressions, find_document_date
from app.services.analysis import analyze_patient
from app.services.storage import load_decrypted
from app.services.text_extraction import ExtractionError, extract_text

logger = logging.getLogger("medtimeline.processing")


def _now():
    return datetime.now(timezone.utc)


def enqueue(db: Session, doc: Document) -> ProcessingJob:
    job = ProcessingJob(document_id=doc.id, status=ProcessingStatus.QUEUED)
    doc.processing_status = ProcessingStatus.QUEUED
    db.add(job)
    db.commit()
    return job


def run_job(job_id: int, session_factory=SessionLocal) -> None:
    db = session_factory()
    try:
        job = db.get(ProcessingJob, job_id)
        if job is None:
            return
        doc = db.get(Document, job.document_id)
        job.status = doc.processing_status = ProcessingStatus.PROCESSING
        job.started_at = _now()
        db.commit()
        try:
            process_document(db, doc)
            job.status = doc.processing_status = ProcessingStatus.COMPLETED
        except (ExtractionError, ModelUnavailable) as exc:
            db.rollback()
            job, doc = db.get(ProcessingJob, job_id), db.get(Document, job.document_id)
            job.status = doc.processing_status = ProcessingStatus.FAILED
            job.error_message = str(exc)
        except Exception as exc:  # unexpected — log full trace, show a safe message
            logger.exception("Processing job %s failed", job_id)
            db.rollback()
            job, doc = db.get(ProcessingJob, job_id), db.get(Document, job.document_id)
            job.status = doc.processing_status = ProcessingStatus.FAILED
            job.error_message = f"Internal processing error ({type(exc).__name__})."
        job.completed_at = _now()
        db.commit()
    finally:
        db.close()


def process_document(db: Session, doc: Document) -> None:
    data = load_decrypted(doc.storage_path)
    pages = extract_text(doc.file_type, data)

    # Reprocessing replaces previous results for this document.
    db.execute(delete(Event).where(Event.document_id == doc.id))
    db.execute(delete(ExtractedEntity).where(ExtractedEntity.document_id == doc.id))
    db.execute(delete(DocumentPage).where(DocumentPage.document_id == doc.id))

    doc.page_count = len(pages)
    doc.document_date = find_document_date(pages[0].text) if pages else None
    doc.nlp_extractor = extractor_label()
    ctx = DocumentContext(reference_date=doc.document_date)

    for page in pages:
        db.add(DocumentPage(document_id=doc.id, page_number=page.page_number, text=page.text, ocr_used=page.ocr_used))
        temporal = extract_temporal_expressions(page.text, doc.document_date)
        entities = extract_entities(page.text, temporal)
        rows: dict[int, ExtractedEntity] = {}
        for e in entities:
            row = ExtractedEntity(
                document_id=doc.id,
                page_number=page.page_number,
                entity_text=e.text[:500],
                entity_type=e.type,
                start_position=e.start,
                end_position=e.end,
                confidence=e.confidence,
                extraction_method=e.method[:120],
            )
            db.add(row)
            rows[id(e)] = row
        for ev in extract_events_from_page(page.text, page.page_number, entities, temporal, ctx):
            db.add(
                Event(
                    patient_id=doc.patient_id,
                    document_id=doc.id,
                    event_type=ev.event_type,
                    title=ev.title[:255],
                    description=ev.description,
                    event_date=ev.event_date,
                    event_date_end=ev.event_date_end,
                    date_precision=ev.date_precision,
                    date_text=ev.date_text[:255] if ev.date_text else None,
                    date_source=ev.date_source,
                    source_page=ev.page,
                    source_text=ev.source_text,
                    source_start=ev.source_start,
                    source_end=ev.source_end,
                    confidence=ev.confidence,
                    extraction_method=ev.method,
                    entities=[rows[id(e)] for e in ev.entities if id(e) in rows],
                )
            )
    db.flush()
    analyze_patient(db, doc.patient_id)


def latest_job(db: Session, document_id: int) -> ProcessingJob | None:
    return db.scalar(
        select(ProcessingJob).where(ProcessingJob.document_id == document_id).order_by(ProcessingJob.id.desc())
    )
