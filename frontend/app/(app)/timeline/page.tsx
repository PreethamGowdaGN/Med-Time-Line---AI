"use client";

import { Suspense, useEffect, useState } from "react";
import { AlertTriangle, ArrowDownWideNarrow, ArrowUpNarrowWide, CalendarX, Printer, Search } from "lucide-react";
import { EventCard } from "@/components/events/event-card";
import { PatientPicker } from "@/components/layout/patient-picker";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardBody, EmptyState, ErrorState, Input, PageHeader, Select, SkeletonList } from "@/components/ui/primitives";
import { useApi, usePatientParam } from "@/hooks/use-api";
import { EVENT_COLORS, EVENT_LABELS, EVENT_TYPES, formatEventDate } from "@/lib/utils";
import { api } from "@/services/api";
import type { MedicalEvent, Timeline, TimelineItem } from "@/types";

function useDebounced<T>(value: T, ms = 300) {
  const [v, setV] = useState(value);
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}

function TimelineInner() {
  const [patientId, setPatientId] = usePatientParam();
  const [order, setOrder] = useState<"oldest" | "newest">("oldest");
  const [type, setType] = useState("");
  const [q, setQ] = useState("");
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const dq = useDebounced(q);
  const tl = useApi<Timeline>(
    patientId ? () => api.timeline(patientId, { order, event_type: type || undefined, q: dq || undefined, verified_only: verifiedOnly }) : null,
    [patientId, order, type, dq, verifiedOnly],
  );

  const replace = (u: MedicalEvent) => {
    if (u.verification_status === "rejected" || (u.event_date !== null) !== tl.data?.dated.some((i) => i.event.id === u.id)) {
      tl.reload(true); // event left the timeline or moved between dated/undated
      return;
    }
    tl.setData((prev) => prev && ({
      ...prev,
      dated: prev.dated.map((i) => (i.event.id === u.id ? { ...i, event: u } : i)),
      undated: prev.undated.map((i) => (i.event.id === u.id ? { ...i, event: u } : i)),
    }));
  };

  const groups: [string, TimelineItem[]][] = [];
  tl.data?.dated.forEach((item) => {
    const year = item.event.event_date!.slice(0, 4);
    const last = groups[groups.length - 1];
    if (last && last[0] === year) last[1].push(item);
    else groups.push([year, [item]]);
  });

  return (
    <>
      <PageHeader
        title="Medical timeline"
        description="Chronological view built from extracted events. Dates are shown only to the precision the documents support."
        action={patientId && <Button variant="outline" onClick={() => window.print()} className="no-print"><Printer /> Print</Button>}
      />
      <Card className="no-print mb-6">
        <CardBody className="flex flex-wrap items-center gap-3">
          <PatientPicker value={patientId} onChange={setPatientId} />
          {patientId && (
            <>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
                <Input aria-label="Search events" placeholder="Search events…" className="w-52 pl-9" value={q} onChange={(e) => setQ(e.target.value)} />
              </div>
              <Select aria-label="Filter by category" className="w-48" value={type} onChange={(e) => setType(e.target.value)}>
                <option value="">All categories</option>
                {EVENT_TYPES.map((t) => <option key={t} value={t}>{EVENT_LABELS[t]}</option>)}
              </Select>
              <Button variant="outline" onClick={() => setOrder((o) => (o === "oldest" ? "newest" : "oldest"))} aria-label="Toggle sort order">
                {order === "oldest" ? <><ArrowUpNarrowWide /> Oldest first</> : <><ArrowDownWideNarrow /> Newest first</>}
              </Button>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="size-4 accent-brand-600" checked={verifiedOnly} onChange={(e) => setVerifiedOnly(e.target.checked)} />
                Verified only
              </label>
            </>
          )}
        </CardBody>
      </Card>

      {!patientId ? null : tl.error ? <ErrorState message={tl.error} onRetry={() => tl.reload()} />
        : tl.loading || !tl.data ? <SkeletonList rows={5} /> : (
          <div className="space-y-8">
            <div className="hidden print:block">
              <h2 className="text-lg font-semibold">Patient {tl.data.patient_code}</h2>
              <p className="text-xs">Automatically generated document timeline — not a clinical assessment.</p>
            </div>

            {tl.data.conflicts.length > 0 && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 p-4">
                <p className="mb-2 flex items-center gap-2 text-sm font-semibold text-rose-800"><AlertTriangle className="size-4" /> {tl.data.conflicts.length} conflict(s) need review</p>
                <ul className="space-y-1 text-sm text-rose-800">{tl.data.conflicts.map((c, i) => <li key={i}>• {c.message}</li>)}</ul>
              </div>
            )}

            {tl.data.dated.length === 0 && tl.data.undated.length === 0 ? (
              <EmptyState title="No events" description={q || type || verifiedOnly ? "No events match the current filters." : "Upload and process this patient's documents to build a timeline."} />
            ) : null}

            {groups.map(([year, items]) => (
              <section key={year} aria-label={`Events in ${year}`}>
                <h2 className="mb-3 text-sm font-semibold text-muted">{year}</h2>
                <ol className="relative space-y-4 border-l-2 border-brand-100 pl-6">
                  {items.map((item) => (
                    <li key={item.event.id} className="relative">
                      <span className="absolute -left-[33px] top-5 size-4 rounded-full border-[3px] border-white ring-2 ring-brand-100"
                        style={{ background: EVENT_COLORS[item.event.event_type] }} aria-hidden />
                      <p className="mb-1 text-xs font-medium text-brand-700">
                        {formatEventDate(item.event.event_date, item.event.date_precision)}
                        {item.uncertain_date && <Badge tone="amber" className="ml-2">approximate</Badge>}
                      </p>
                      <EventCard event={item.event} uncertaintyReasons={item.uncertainty_reasons} conflicts={item.conflicts} onChange={replace} />
                    </li>
                  ))}
                </ol>
              </section>
            ))}

            {tl.data.undated.length > 0 && (
              <section aria-label="Events without a known date">
                <h2 className="mb-1 flex items-center gap-2 text-sm font-semibold text-muted"><CalendarX className="size-4" /> Events without a known date ({tl.data.undated.length})</h2>
                <p className="mb-3 text-xs text-muted">The documents do not state when these happened, so no date has been assigned. Correct an event to add a date you have verified.</p>
                <div className="grid gap-3 md:grid-cols-2">
                  {tl.data.undated.map((item) => (
                    <EventCard key={item.event.id} event={item.event} conflicts={item.conflicts} onChange={replace} />
                  ))}
                </div>
              </section>
            )}
          </div>
        )}
    </>
  );
}

export default function TimelinePage() {
  return <Suspense><TimelineInner /></Suspense>;
}
