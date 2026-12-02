"use client";

import Link from "next/link";
import { useState } from "react";
import { AlertTriangle, Check, ChevronDown, ExternalLink, Pencil, RotateCcw, X } from "lucide-react";
import { toast } from "sonner";
import { EventEditor } from "./event-editor";
import { Button } from "@/components/ui/button";
import { Badge, StatusBadge } from "@/components/ui/primitives";
import { DATE_SOURCE_LABELS, EVENT_COLORS, EVENT_LABELS, cn, confidenceLabel, formatEventDate } from "@/lib/utils";
import { ApiError, api } from "@/services/api";
import type { MedicalEvent } from "@/types";

interface Props {
  event: MedicalEvent;
  uncertaintyReasons?: string[];
  conflicts?: string[];
  onChange?: (e: MedicalEvent) => void;
  showPatientLink?: boolean;
  defaultOpen?: boolean;
  highlighted?: boolean;
}

export function EventCard({ event, uncertaintyReasons = [], conflicts = [], onChange, defaultOpen = false, highlighted }: Props) {
  const [open, setOpen] = useState(defaultOpen);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  const setStatus = async (status: "verified" | "rejected" | "pending") => {
    setBusy(status);
    try {
      const updated = await api.verifyEvent(event.id, status);
      onChange?.(updated);
      toast.success(status === "verified" ? "Event verified" : status === "rejected" ? "Event rejected" : "Moved back to review");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not update");
    } finally {
      setBusy(null);
    }
  };

  const color = EVENT_COLORS[event.event_type];
  return (
    <article id={`event-${event.id}`} className={cn("print-break rounded-xl border bg-white", highlighted ? "border-brand-400 ring-2 ring-brand-100" : "border-line", conflicts.length && "border-rose-200")}>
      <button className="flex w-full items-start gap-3 p-4 text-left" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <span className="mt-1.5 size-2.5 shrink-0 rounded-full" style={{ background: color }} aria-hidden />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold" style={{ color }}>{EVENT_LABELS[event.event_type]}</span>
            <span className={cn("text-xs", event.event_date ? "text-ink" : "italic text-muted")}>{formatEventDate(event.event_date, event.date_precision)}</span>
            {uncertaintyReasons.length > 0 && <Badge tone="amber" title={uncertaintyReasons.join("; ")}><AlertTriangle className="size-3" /> Uncertain date</Badge>}
            {conflicts.length > 0 && <Badge tone="red"><AlertTriangle className="size-3" /> Conflict</Badge>}
            <StatusBadge status={event.verification_status} />
          </div>
          <h3 className="mt-1 text-sm font-semibold text-ink">{event.title}</h3>
          <p className="mt-0.5 line-clamp-2 text-sm text-muted">{event.description}</p>
          <p className="mt-1 text-[11px] text-slate-500">
            {event.document_filename} · p.{event.source_page} · confidence: {confidenceLabel(event)}
          </p>
        </div>
        <ChevronDown className={cn("mt-1 size-4 shrink-0 text-muted transition-transform", open && "rotate-180")} aria-hidden />
      </button>

      {open && (
        <div className="space-y-4 border-t border-line p-4 text-sm">
          {conflicts.map((c, i) => (
            <p key={i} className="flex items-start gap-2 rounded-lg bg-rose-50 px-3 py-2 text-rose-800"><AlertTriangle className="mt-0.5 size-4 shrink-0" />{c}</p>
          ))}
          {uncertaintyReasons.length > 0 && (
            <ul className="rounded-lg bg-amber-50 px-3 py-2 text-amber-900">
              {uncertaintyReasons.map((r) => <li key={r}>• {r}</li>)}
            </ul>
          )}
          <blockquote className="rounded-lg border-l-4 border-brand-300 bg-slate-50 px-4 py-3 text-ink">
            “{event.source_text}”
            <footer className="mt-2 flex flex-wrap items-center gap-3 text-xs text-muted">
              <span>{event.document_filename}, page {event.source_page}</span>
              <Link href={`/documents/${event.document_id}?page=${event.source_page}&event=${event.id}`} className="inline-flex items-center gap-1 font-medium text-brand-700 hover:underline">
                Open source passage <ExternalLink className="size-3" />
              </Link>
            </footer>
          </blockquote>
          <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
            <div><dt className="text-xs text-muted">Date expression</dt><dd>{event.date_text ? `“${event.date_text}”` : "—"}</dd></div>
            <div><dt className="text-xs text-muted">Date source</dt><dd>{DATE_SOURCE_LABELS[event.date_source]}</dd></div>
            <div><dt className="text-xs text-muted">Normalised</dt><dd>{event.event_date ? `${event.event_date}${event.event_date_end && event.event_date_end !== event.event_date ? ` → ${event.event_date_end}` : ""} (${event.date_precision})` : "Not available"}</dd></div>
            <div><dt className="text-xs text-muted">Extraction</dt><dd>{event.extraction_method} · {confidenceLabel(event)}</dd></div>
          </dl>
          {event.entities.filter((e) => e.entity_type !== "DATE").length > 0 && (
            <div>
              <p className="mb-1.5 text-xs text-muted">Associated entities</p>
              <div className="flex flex-wrap gap-1.5">
                {event.entities.filter((e) => e.entity_type !== "DATE").map((e) => (
                  <span key={e.id} className={`ent-${e.entity_type} rounded px-1.5 py-0.5 text-xs`} title={`${e.entity_type} · ${e.extraction_method}${e.confidence !== null ? ` · ${(e.confidence * 100).toFixed(0)}%` : ""}`}>
                    {e.entity_text} <span className="text-[10px] text-slate-500">{e.entity_type}</span>
                  </span>
                ))}
              </div>
            </div>
          )}
          {onChange && (editing ? (
            <EventEditor event={event} onCancel={() => setEditing(false)} onSaved={(e) => { setEditing(false); onChange(e); }} />
          ) : (
            <div className="no-print flex flex-wrap gap-2">
              {event.verification_status !== "verified" && event.verification_status !== "corrected" && (
                <Button size="sm" variant="success" loading={busy === "verified"} onClick={() => setStatus("verified")}><Check /> Verify</Button>
              )}
              <Button size="sm" variant="outline" onClick={() => setEditing(true)}><Pencil /> Correct</Button>
              {event.verification_status !== "rejected" ? (
                <Button size="sm" variant="ghost" className="text-rose-700" loading={busy === "rejected"} onClick={() => setStatus("rejected")}><X /> Reject</Button>
              ) : (
                <Button size="sm" variant="ghost" loading={busy === "pending"} onClick={() => setStatus("pending")}><RotateCcw /> Restore</Button>
              )}
            </div>
          ))}
        </div>
      )}
    </article>
  );
}
