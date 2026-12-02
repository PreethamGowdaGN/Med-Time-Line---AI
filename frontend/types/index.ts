// TypeScript mirrors of the FastAPI response schemas (backend/app/schemas/__init__.py).

export type Role = "admin" | "professional";
export type EventType =
  | "admission" | "discharge" | "consultation" | "diagnosis"
  | "procedure" | "prescription" | "lab_test" | "follow_up";
export type Precision = "day" | "month" | "year" | "unknown";
export type VerificationStatus = "pending" | "verified" | "corrected" | "rejected";
export type RelationType = "BEFORE" | "AFTER" | "DURING" | "OVERLAPS" | "EQUAL" | "UNKNOWN";

export interface User {
  id: number;
  name: string;
  email: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface Patient {
  id: number;
  internal_patient_code: string;
  notes: string | null;
  is_synthetic: boolean;
  created_by: number | null;
  created_at: string;
  document_count: number;
  event_count: number;
}

export interface DocumentSummary {
  id: number;
  patient_id: number;
  patient_code: string | null;
  filename: string;
  file_type: "pdf" | "docx" | "txt";
  size_bytes: number;
  page_count: number | null;
  processing_status: "uploaded" | "queued" | "processing" | "completed" | "failed";
  document_date: string | null;
  nlp_extractor: string | null;
  created_at: string;
  error_message: string | null;
}

export interface Entity {
  id: number;
  page_number: number;
  entity_text: string;
  entity_type: string;
  start_position: number;
  end_position: number;
  confidence: number | null;
  extraction_method: string;
}

export interface DocumentDetail extends DocumentSummary {
  pages: { page_number: number; text: string; ocr_used: boolean }[];
  entities: Entity[];
  event_count: number;
}

export interface MedicalEvent {
  id: number;
  patient_id: number;
  document_id: number;
  document_filename: string | null;
  event_type: EventType;
  title: string;
  description: string;
  event_date: string | null;
  event_date_end: string | null;
  date_precision: Precision;
  date_text: string | null;
  date_source: "explicit" | "relative" | "document_header" | "manual" | "none";
  source_page: number;
  source_text: string;
  source_start: number;
  source_end: number;
  confidence: number | null;
  extraction_method: string;
  verification_status: VerificationStatus;
  verified_at: string | null;
  duplicate_of_id: number | null;
  entities: Entity[];
}

export interface TimelineItem {
  event: MedicalEvent;
  uncertain_date: boolean;
  uncertainty_reasons: string[];
  conflicts: string[];
}

export interface Conflict {
  event_ids: number[];
  kind: string;
  message: string;
}

export interface Timeline {
  patient_id: number;
  patient_code: string;
  order: "oldest" | "newest";
  dated: TimelineItem[];
  undated: TimelineItem[];
  conflicts: Conflict[];
}

export interface DuplicateCandidate {
  id: number;
  event_a_id: number;
  event_b_id: number;
  similarity: number;
  method: string;
  date_conflict: boolean;
  status: "pending" | "confirmed" | "rejected";
}

export interface Graph {
  nodes: {
    id: number;
    title: string;
    event_type: EventType;
    event_date: string | null;
    date_precision: Precision;
    verification_status: VerificationStatus;
    document_filename: string | null;
  }[];
  edges: {
    id: number;
    source: number;
    target: number;
    relationship_type: RelationType;
    method: string;
    evidence: string;
    confidence: number | null;
  }[];
  duplicates: DuplicateCandidate[];
  conflicts: Conflict[];
}

export interface DashboardStats {
  total_documents: number;
  total_events: number;
  documents_awaiting_processing: number;
  events_requiring_verification: number;
  events_by_type: Record<string, number>;
  recent_documents: DocumentSummary[];
  recent_patients: Patient[];
}

export interface SummaryLine {
  event_id: number;
  date_display: string;
  title: string;
  passage: string;
  document: string;
  page: number;
  verification_status: VerificationStatus;
}

export interface Summary {
  disclaimer: string;
  include_unverified: boolean;
  events_included: number;
  events_excluded_unverified: number;
  patient_code: string;
  is_synthetic: boolean;
  sections: { key: string; label: string; items: SummaryLine[] }[];
}

export interface JobStatus {
  document_id: number;
  processing_status: DocumentSummary["processing_status"];
  job_id: number | null;
  job_status: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface UploadResult {
  uploaded: DocumentSummary[];
  rejected: { filename: string; reason: string }[];
}

export interface NlpStatus {
  nlp_mode: "biobert" | "lexicon";
  base_model: string;
  ner_models: string[];
  ner_loaded: string[];
  sbert_model: string;
}

export interface AuditEntry {
  id: number;
  user_id: number | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  ip_address: string | null;
  details: string | null;
  created_at: string;
}
