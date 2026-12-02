from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

EventTypeLit = Literal[
    "admission", "discharge", "consultation", "diagnosis", "procedure", "prescription", "lab_test", "follow_up"
]
PrecisionLit = Literal["day", "month", "year", "unknown"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth / users
class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
            raise ValueError("Password must contain letters and numbers")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(ORM):
    id: int
    name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime


class UserAdminUpdate(BaseModel):
    role: Literal["admin", "professional"] | None = None
    is_active: bool | None = None


class AccessGrantIn(BaseModel):
    user_id: int


# ---------------------------------------------------------------- patients
class PatientCreate(BaseModel):
    internal_patient_code: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_\-]{2,63}$")
    notes: str | None = Field(default=None, max_length=1000)
    is_synthetic: bool = False


class PatientUpdate(BaseModel):
    notes: str | None = Field(default=None, max_length=1000)
    is_synthetic: bool | None = None


class PatientOut(ORM):
    id: int
    internal_patient_code: str
    notes: str | None
    is_synthetic: bool
    created_by: int | None
    created_at: datetime
    document_count: int = 0
    event_count: int = 0


# ---------------------------------------------------------------- documents
class DocumentOut(ORM):
    id: int
    patient_id: int
    patient_code: str | None = None
    filename: str
    file_type: str
    size_bytes: int
    page_count: int | None
    processing_status: str
    document_date: date | None
    nlp_extractor: str | None
    created_at: datetime
    error_message: str | None = None


class PageOut(ORM):
    page_number: int
    text: str
    ocr_used: bool


class EntityOut(ORM):
    id: int
    page_number: int
    entity_text: str
    entity_type: str
    start_position: int
    end_position: int
    confidence: float | None
    extraction_method: str


class DocumentDetail(DocumentOut):
    pages: list[PageOut]
    entities: list[EntityOut]
    event_count: int


class UploadResult(BaseModel):
    uploaded: list[DocumentOut]
    rejected: list[dict]


class JobStatus(BaseModel):
    document_id: int
    processing_status: str
    job_id: int | None
    job_status: str | None
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None


# ---------------------------------------------------------------- events
class EventOut(ORM):
    id: int
    patient_id: int
    document_id: int
    document_filename: str | None = None
    event_type: str
    title: str
    description: str
    event_date: date | None
    event_date_end: date | None
    date_precision: str
    date_text: str | None
    date_source: str
    source_page: int
    source_text: str
    source_start: int
    source_end: int
    confidence: float | None
    extraction_method: str
    verification_status: str
    verified_at: datetime | None
    duplicate_of_id: int | None
    entities: list[EntityOut] = []


class EventUpdate(BaseModel):
    event_type: EventTypeLit | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=1, max_length=5000)
    event_date: date | None = None
    event_date_end: date | None = None
    date_precision: PrecisionLit | None = None
    clear_date: bool = False


class VerifyIn(BaseModel):
    status: Literal["verified", "rejected", "pending"] = "verified"


class DuplicateReviewIn(BaseModel):
    status: Literal["confirmed", "rejected"]


# ---------------------------------------------------------------- timeline / graph
class TimelineItemOut(BaseModel):
    event: EventOut
    uncertain_date: bool
    uncertainty_reasons: list[str]
    conflicts: list[str]


class ConflictOut(BaseModel):
    event_ids: list[int]
    kind: str
    message: str


class TimelineOut(BaseModel):
    patient_id: int
    patient_code: str
    order: Literal["oldest", "newest"]
    dated: list[TimelineItemOut]
    undated: list[TimelineItemOut]
    conflicts: list[ConflictOut]


class GraphNode(BaseModel):
    id: int
    title: str
    event_type: str
    event_date: date | None
    date_precision: str
    verification_status: str
    document_filename: str | None


class GraphEdge(BaseModel):
    id: int
    source: int
    target: int
    relationship_type: str
    method: str
    evidence: str
    confidence: float | None


class DuplicateOut(BaseModel):
    id: int
    event_a_id: int
    event_b_id: int
    similarity: float
    method: str
    date_conflict: bool
    status: str


class GraphOut(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    duplicates: list[DuplicateOut]
    conflicts: list[ConflictOut]


class DashboardStats(BaseModel):
    total_documents: int
    total_events: int
    documents_awaiting_processing: int
    events_requiring_verification: int
    events_by_type: dict[str, int]
    recent_documents: list[DocumentOut]
    recent_patients: list[PatientOut]
