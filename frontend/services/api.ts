import type {
  AuditEntry, DashboardStats, DocumentDetail, DocumentSummary, DuplicateCandidate, Graph, JobStatus,
  MedicalEvent, NlpStatus, Patient, Summary, Timeline, UploadResult, User,
} from "@/types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const HEADERS = { "X-Requested-With": "MedTimeline" };

function detailMessage(body: unknown, status: number): string {
  const d = (body as { detail?: unknown })?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    return d.map((e: { loc?: string[]; msg?: string }) => `${(e.loc ?? []).slice(1).join(".")}: ${e.msg}`).join("; ");
  }
  return `Request failed (${status})`;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { ...HEADERS, ...(init.headers as Record<string, string>) };
  if (init.body && !(init.body instanceof FormData)) headers["Content-Type"] = "application/json";
  const res = await fetch(path, { ...init, headers, credentials: "same-origin", cache: "no-store" });
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  const body = text ? JSON.parse(text) : undefined;
  if (!res.ok) throw new ApiError(res.status, detailMessage(body, res.status));
  return body as T;
}

const json = (body: unknown) => JSON.stringify(body);
const qs = (params: Record<string, string | number | boolean | undefined | null>) => {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  });
  const s = p.toString();
  return s ? `?${s}` : "";
};

/** Upload with progress events (fetch cannot report upload progress). */
export function uploadDocuments(
  patientId: number,
  files: File[],
  onProgress: (fraction: number) => void,
): Promise<UploadResult> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("patient_id", String(patientId));
    form.append("auto_process", "true");
    files.forEach((f) => form.append("files", f));
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/documents/upload");
    xhr.setRequestHeader("X-Requested-With", "MedTimeline");
    xhr.withCredentials = true;
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () => {
      let body: unknown;
      try { body = JSON.parse(xhr.responseText); } catch { body = undefined; }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as UploadResult);
      else reject(new ApiError(xhr.status, detailMessage(body, xhr.status)));
    };
    xhr.onerror = () => reject(new ApiError(0, "Network error during upload"));
    xhr.send(form);
  });
}

export const api = {
  // auth
  me: () => request<User>("/api/auth/me"),
  login: (email: string, password: string) => request<User>("/api/auth/login", { method: "POST", body: json({ email, password }) }),
  register: (name: string, email: string, password: string) =>
    request<User>("/api/auth/register", { method: "POST", body: json({ name, email, password }) }),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),

  dashboard: () => request<DashboardStats>("/api/dashboard"),
  nlpStatus: () => request<NlpStatus>("/api/nlp/status"),

  // patients
  patients: (q?: string) => request<Patient[]>(`/api/patients${qs({ q })}`),
  patient: (id: number) => request<Patient>(`/api/patients/${id}`),
  createPatient: (body: { internal_patient_code: string; notes?: string; is_synthetic?: boolean }) =>
    request<Patient>("/api/patients", { method: "POST", body: json(body) }),
  updatePatient: (id: number, body: { notes?: string | null; is_synthetic?: boolean }) =>
    request<Patient>(`/api/patients/${id}`, { method: "PUT", body: json(body) }),
  deletePatient: (id: number) => request<void>(`/api/patients/${id}`, { method: "DELETE" }),

  // documents
  documents: (params: { patient_id?: number; status?: string } = {}) => request<DocumentSummary[]>(`/api/documents${qs(params)}`),
  document: (id: number) => request<DocumentDetail>(`/api/documents/${id}`),
  deleteDocument: (id: number) => request<void>(`/api/documents/${id}`, { method: "DELETE" }),
  processDocument: (id: number) => request<JobStatus>(`/api/documents/${id}/process`, { method: "POST" }),
  documentStatus: (id: number) => request<JobStatus>(`/api/documents/${id}/status`),
  documentFileUrl: (id: number) => `/api/documents/${id}/file`,

  // events
  patientEvents: (pid: number, params: { event_type?: string; verification_status?: string; document_id?: number } = {}) =>
    request<MedicalEvent[]>(`/api/patients/${pid}/events${qs(params)}`),
  eventQueue: (verification_status = "pending") => request<MedicalEvent[]>(`/api/events${qs({ verification_status })}`),
  updateEvent: (id: number, body: Partial<Pick<MedicalEvent, "event_type" | "title" | "description" | "event_date" | "date_precision">> & { clear_date?: boolean }) =>
    request<MedicalEvent>(`/api/events/${id}`, { method: "PUT", body: json(body) }),
  verifyEvent: (id: number, status: "verified" | "rejected" | "pending") =>
    request<MedicalEvent>(`/api/events/${id}/verify`, { method: "POST", body: json({ status }) }),

  // timeline / graph
  timeline: (pid: number, params: { order?: string; event_type?: string; q?: string; verified_only?: boolean } = {}) =>
    request<Timeline>(`/api/patients/${pid}/timeline${qs(params)}`),
  relationships: (pid: number) => request<Graph>(`/api/patients/${pid}/relationships`),
  duplicates: (pid: number) => request<DuplicateCandidate[]>(`/api/patients/${pid}/duplicates`),
  reviewDuplicate: (id: number, status: "confirmed" | "rejected") =>
    request<DuplicateCandidate>(`/api/duplicates/${id}/review`, { method: "POST", body: json({ status }) }),

  // reports
  summary: (pid: number, include_unverified = false) => request<Summary>(`/api/patients/${pid}/summary${qs({ include_unverified })}`),
  exportUrl: (pid: number, format: "pdf" | "csv", verified_only = false) =>
    `/api/patients/${pid}/export${qs({ format, verified_only })}`,

  // admin
  users: () => request<User[]>("/api/admin/users"),
  updateUser: (id: number, body: { role?: string; is_active?: boolean }) =>
    request<User>(`/api/admin/users/${id}`, { method: "PATCH", body: json(body) }),
  patientAccess: (pid: number) => request<User[]>(`/api/admin/patients/${pid}/access`),
  grantAccess: (pid: number, user_id: number) =>
    request<void>(`/api/admin/patients/${pid}/access`, { method: "POST", body: json({ user_id }) }),
  revokeAccess: (pid: number, uid: number) => request<void>(`/api/admin/patients/${pid}/access/${uid}`, { method: "DELETE" }),
  auditLogs: () => request<AuditEntry[]>("/api/admin/audit-logs"),
};
