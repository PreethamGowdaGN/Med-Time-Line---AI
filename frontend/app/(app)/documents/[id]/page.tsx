"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { ArrowLeft, Download, RefreshCw, ScanText } from "lucide-react";
import { toast } from "sonner";
import { HighlightedText } from "@/components/documents/highlighted-text";
import { EventCard } from "@/components/events/event-card";
import { Button } from "@/components/ui/button";
import {
  Badge, Card, CardBody, CardHeader, EmptyState, ErrorState, PageHeader, Skeleton, SkeletonList, StatusBadge,
} from "@/components/ui/primitives";
import { useApi } from "@/hooks/use-api";
import { cn, formatEventDate } from "@/lib/utils";
import { ApiError, api } from "@/services/api";

const TYPE_ORDER = ["DISEASE", "SYMPTOM", "MEDICATION", "DOSAGE", "PROCEDURE", "TEST", "BODY_PART", "DATE", "DURATION"];

function DocumentAnalysis() {
  const { id } = useParams<{ id: string }>();
  const did = Number(id);
  const search = useSearchParams();
  const router = useRouter();
  const doc = useApi(() => api.document(did), [did]);
  const events = useApi(() => (doc.data ? api.patientEvents(doc.data.patient_id, { document_id: did }) : Promise.resolve([])), [doc.data?.id, doc.data?.processing_status]);
  const [page, setPage] = useState<number>(Number(search.get("page")) || 1);
  const selectedEvent = Number(search.get("event")) || null;
  const [hidden, setHidden] = useState<Set<string>>(new Set());

  const busy = doc.data?.processing_status === "queued" || doc.data?.processing_status === "processing";
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(() => doc.reload(true), 2000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [busy]);

  const pageEntities = useMemo(() => (doc.data?.entities ?? []).filter((e) => e.page_number === page), [doc.data, page]);
  const selected = events.data?.find((e) => e.id === selectedEvent) ?? null;

  if (doc.error) return <ErrorState message={doc.error} />;
  if (doc.loading || !doc.data) return <div className="space-y-4"><Skeleton className="h-10 w-80" /><Skeleton className="h-96" /></div>;
  const d = doc.data;
  const pageText = d.pages.find((p) => p.page_number === page);
  const grouped = TYPE_ORDER.map((t) => [t, d.entities.filter((e) => e.entity_type === t)] as const).filter(([, l]) => l.length);
  const visibleEntities = pageEntities.filter((e) => !hidden.has(e.entity_type));

  const reprocess = async () => {
    try {
      await api.processDocument(did);
      toast.success("Processing restarted");
      doc.reload(true);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not start processing");
    }
  };

  const selectEvent = (eid: number, p: number) => {
    setPage(p);
    router.replace(`/documents/${did}?page=${p}&event=${eid}`, { scroll: false });
  };

  return (
    <>
      <Link href={`/patients/${d.patient_id}`} className="no-print mb-3 inline-flex items-center gap-1 text-sm text-muted hover:text-ink"><ArrowLeft className="size-4" /> {d.patient_code}</Link>
      <PageHeader
        title={d.filename}
        description={<span className="flex flex-wrap items-center gap-2">
          <StatusBadge status={d.processing_status} />
          <span>{d.file_type.toUpperCase()} · {d.page_count ?? "?"} page(s)</span>
          {d.document_date && <span>· Document date {formatEventDate(d.document_date, "day")}</span>}
          {d.nlp_extractor && <Badge tone={d.nlp_extractor.startsWith("biobert") ? "blue" : "amber"}>{d.nlp_extractor}</Badge>}
        </span>}
        action={<div className="flex gap-2">
          <Button variant="outline" asChild><a href={api.documentFileUrl(did)} target="_blank" rel="noreferrer"><Download /> Original</a></Button>
          <Button variant="outline" onClick={reprocess} disabled={busy}><RefreshCw /> Reprocess</Button>
        </div>}
      />
      {d.error_message && <div className="mb-4"><ErrorState message={d.error_message} /></div>}
      {busy && <div className="mb-4 rounded-xl bg-brand-50 px-4 py-3 text-sm text-brand-800">Processing… this page refreshes automatically.</div>}

      <div className="grid gap-6 xl:grid-cols-5">
        <Card className="xl:col-span-3">
          <CardHeader
            title="Extracted text"
            description={pageText?.ocr_used ? <span className="inline-flex items-center gap-1"><ScanText className="size-3" /> Text recognised with OCR — check carefully</span> : "Entities are highlighted; hover for type and source"}
            action={d.pages.length > 1 && (
              <div className="flex gap-1">
                {d.pages.map((p) => (
                  <button key={p.page_number} onClick={() => setPage(p.page_number)}
                    className={cn("size-8 rounded-md text-xs", p.page_number === page ? "bg-brand-600 text-white" : "bg-slate-100 text-muted")}
                    aria-label={`Page ${p.page_number}`}>{p.page_number}</button>
                ))}
              </div>
            )}
          />
          <CardBody>
            <div className="mb-3 flex flex-wrap gap-1.5">
              {TYPE_ORDER.filter((t) => pageEntities.some((e) => e.entity_type === t)).map((t) => (
                <button key={t} onClick={() => setHidden((h) => { const n = new Set(h); if (n.has(t)) n.delete(t); else n.add(t); return n; })}
                  className={cn(`ent-${t} rounded px-2 py-0.5 text-[11px] font-medium`, hidden.has(t) && "opacity-30")} aria-pressed={!hidden.has(t)}>
                  {t.replace("_", " ")}
                </button>
              ))}
            </div>
            <div className="max-h-[70vh] overflow-auto rounded-xl bg-slate-50 p-4">
              {pageText?.text ? (
                <HighlightedText text={pageText.text} entities={visibleEntities}
                  passage={selected && selected.source_page === page ? { start: selected.source_start, end: selected.source_end } : null} />
              ) : <p className="text-sm text-muted">{d.pages.length ? "No text on this page." : "Text has not been extracted yet."}</p>}
            </div>
          </CardBody>
        </Card>

        <div className="space-y-6 xl:col-span-2">
          <Card>
            <CardHeader title={`Extracted events (${events.data?.length ?? 0})`} description="Click an event's “Open source passage” to outline it in the text" />
            <CardBody className="max-h-[60vh] space-y-3 overflow-auto">
              {events.loading ? <SkeletonList rows={3} /> : events.data?.length ? events.data.map((ev) => (
                <div key={ev.id} onClickCapture={() => selectEvent(ev.id, ev.source_page)}>
                  <EventCard event={ev} highlighted={ev.id === selectedEvent} defaultOpen={ev.id === selectedEvent}
                    onChange={(u) => events.setData((prev) => (prev ?? []).map((x) => (x.id === u.id ? u : x)))} />
                </div>
              )) : <EmptyState title="No events extracted" description={d.processing_status === "completed" ? "No event triggers were found in this document." : undefined} />}
            </CardBody>
          </Card>

          <Card>
            <CardHeader title={`Detected entities (${d.entities.length})`} description="Scores are model probabilities; lexicon/regex matches have no score" />
            <CardBody className="max-h-96 space-y-4 overflow-auto">
              {grouped.length ? grouped.map(([type, list]) => (
                <div key={type}>
                  <p className="mb-1.5 text-xs font-semibold text-muted">{type.replace("_", " ")} · {list.length}</p>
                  <div className="flex flex-wrap gap-1.5">
                    {list.map((e) => (
                      <button key={e.id} onClick={() => setPage(e.page_number)} className={`ent-${type} rounded px-1.5 py-0.5 text-xs`}
                        title={`${e.extraction_method} · page ${e.page_number}`}>
                        {e.entity_text}
                        <span className="ml-1 text-[10px] text-slate-500">{e.confidence !== null ? `${(e.confidence * 100).toFixed(0)}%` : "rule"}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )) : <EmptyState title="No entities" />}
            </CardBody>
          </Card>
        </div>
      </div>
    </>
  );
}

export default function DocumentPage() {
  return <Suspense><DocumentAnalysis /></Suspense>;
}
