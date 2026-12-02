from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import utcnow


class EventType(StrEnum):
    ADMISSION = "admission"
    DISCHARGE = "discharge"
    CONSULTATION = "consultation"
    DIAGNOSIS = "diagnosis"
    PROCEDURE = "procedure"
    PRESCRIPTION = "prescription"
    LAB_TEST = "lab_test"
    FOLLOW_UP = "follow_up"


class DatePrecision(StrEnum):
    DAY = "day"
    MONTH = "month"
    YEAR = "year"
    UNKNOWN = "unknown"


class VerificationStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"
    CORRECTED = "corrected"
    REJECTED = "rejected"


class RelationType(StrEnum):
    BEFORE = "BEFORE"
    AFTER = "AFTER"
    DURING = "DURING"
    OVERLAPS = "OVERLAPS"
    EQUAL = "EQUAL"
    UNKNOWN = "UNKNOWN"


event_entities = Table(
    "event_entities",
    Base.metadata,
    Column("event_id", ForeignKey("events.id", ondelete="CASCADE"), primary_key=True),
    Column("entity_id", ForeignKey("extracted_entities.id", ondelete="CASCADE"), primary_key=True),
)


class ExtractedEntity(Base):
    __tablename__ = "extracted_entities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    page_number: Mapped[int] = mapped_column(Integer, default=1)
    entity_text: Mapped[str] = mapped_column(String(500))
    entity_type: Mapped[str] = mapped_column(String(40), index=True)
    # Character offsets into the page text.
    start_position: Mapped[int] = mapped_column(Integer)
    end_position: Mapped[int] = mapped_column(Integer)
    # Model probability for BioBERT entities. NULL for rule/lexicon entities (no score exists).
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    extraction_method: Mapped[str] = mapped_column(String(120))


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (Index("ix_events_patient_date", "patient_id", "event_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(30), index=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    # event_date..event_date_end is the interval the (possibly partial) date covers,
    # e.g. "March 2024" -> 2024-03-01..2024-03-31 with precision "month".
    event_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    event_date_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_precision: Mapped[str] = mapped_column(String(10), default=DatePrecision.UNKNOWN)
    date_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # explicit | relative | document_header | manual | none
    date_source: Mapped[str] = mapped_column(String(20), default="none")
    source_page: Mapped[int] = mapped_column(Integer, default=1)
    source_text: Mapped[str] = mapped_column(Text)
    source_start: Mapped[int] = mapped_column(Integer, default=0)
    source_end: Mapped[int] = mapped_column(Integer, default=0)
    # Mean BioBERT probability of the entities supporting the event. NULL when no model
    # score is available (rule-only extraction) — never a made-up number.
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    extraction_method: Mapped[str] = mapped_column(String(120))
    verification_status: Mapped[str] = mapped_column(String(20), default=VerificationStatus.PENDING, index=True)
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duplicate_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("events.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    entities: Mapped[list[ExtractedEntity]] = relationship(secondary=event_entities, lazy="selectin")
    document: Mapped["Document"] = relationship(lazy="joined")  # noqa: F821


class TemporalRelationship(Base):
    __tablename__ = "temporal_relationships"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    source_event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    target_event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    relationship_type: Mapped[str] = mapped_column(String(10))
    # date_comparison relationships are deterministic given the dates (confidence NULL);
    # explicit_text relationships come from cue phrases ("after the surgery").
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    method: Mapped[str] = mapped_column(String(30))
    evidence: Mapped[str] = mapped_column(Text)


class DuplicateCandidate(Base):
    __tablename__ = "duplicate_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    event_a_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    event_b_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    similarity: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(120))
    date_conflict: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|confirmed|rejected
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
