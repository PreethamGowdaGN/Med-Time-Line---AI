import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { EventType, MedicalEvent, Precision } from "@/types";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const EVENT_LABELS: Record<EventType, string> = {
  admission: "Admission",
  discharge: "Discharge",
  consultation: "Consultation",
  diagnosis: "Condition",
  procedure: "Procedure",
  prescription: "Medication",
  lab_test: "Lab / investigation",
  follow_up: "Follow-up",
};

export const EVENT_COLORS: Record<EventType, string> = {
  admission: "#e11d48",
  discharge: "#f97316",
  consultation: "#346fe6",
  diagnosis: "#9333ea",
  procedure: "#0d9488",
  prescription: "#16a34a",
  lab_test: "#0891b2",
  follow_up: "#64748b",
};

export const EVENT_TYPES = Object.keys(EVENT_LABELS) as EventType[];

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

/** Show a date only to the precision the document supports. Dates are ISO yyyy-mm-dd. */
export function formatEventDate(date: string | null, precision: Precision): string {
  if (!date || precision === "unknown") return "Date not stated";
  const [y, m, d] = date.split("-").map(Number);
  if (precision === "year") return String(y);
  if (precision === "month") return `${MONTHS_LONG[m - 1]} ${y}`;
  return `${d} ${MONTHS[m - 1]} ${y}`;
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export function confidenceLabel(ev: Pick<MedicalEvent, "confidence">): string {
  return ev.confidence === null ? "No model score" : `${Math.round(ev.confidence * 100)}%`;
}

export const DATE_SOURCE_LABELS: Record<MedicalEvent["date_source"], string> = {
  explicit: "Stated in passage",
  relative: "Computed from relative expression",
  document_header: "From document header",
  manual: "Entered by reviewer",
  none: "No date",
};
