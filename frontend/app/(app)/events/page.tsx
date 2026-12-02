"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Upload } from "lucide-react";
import { DocumentTable } from "@/components/documents/document-table";
import { EventCard } from "@/components/events/event-card";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, EmptyState, ErrorState, PageHeader, Select, SkeletonList } from "@/components/ui/primitives";
import { useApi } from "@/hooks/use-api";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

export default function EventsPage() {
  const [tab, setTab] = useState<"queue" | "documents">("queue");
  const [status, setStatus] = useState("pending");
  const events = useApi(() => api.eventQueue(status), [status]);
  const docs = useApi(() => api.documents(), []);

  const processing = docs.data?.some((d) => d.processing_status === "queued" || d.processing_status === "processing");
  useEffect(() => {
    if (!processing) return;
    const t = setInterval(() => docs.reload(true), 2500);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [processing]);

  return (
    <>
      <PageHeader title="Event extraction" description="Review events extracted from documents. Verify, correct or reject each one; open a document to see its entities and source text." />
      <div className="mb-4 flex gap-1 rounded-xl bg-white p-1 ring-1 ring-line" role="tablist">
        {(["queue", "documents"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={cn("rounded-lg px-4 py-2 text-sm", tab === t ? "bg-brand-600 font-medium text-white" : "text-muted hover:text-ink")}>
            {t === "queue" ? `Verification queue${events.data && status === "pending" ? ` (${events.data.length})` : ""}` : "Processed documents"}
          </button>
        ))}
      </div>

      {tab === "queue" ? (
        <Card>
          <CardHeader
            title="Extracted events"
            description="Events from all patient records you can access, newest first"
            action={
              <Select aria-label="Filter by status" className="h-9 w-44" value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="pending">Needs review</option>
                <option value="verified">Verified</option>
                <option value="corrected">Corrected</option>
                <option value="rejected">Rejected</option>
              </Select>
            }
          />
          <CardBody className="space-y-3">
            {events.error ? <ErrorState message={events.error} onRetry={() => events.reload()} />
              : events.loading ? <SkeletonList />
              : events.data?.length ? events.data.map((ev) => (
                <EventCard key={ev.id} event={ev}
                  onChange={(u) => events.setData((prev) => (prev ?? []).map((x) => (x.id === u.id ? u : x)).filter((x) => x.verification_status === status))} />
              ))
              : <EmptyState title={status === "pending" ? "Nothing waiting for review" : "No events with this status"}
                  action={status === "pending" && <Button asChild size="sm"><Link href="/upload"><Upload /> Upload documents</Link></Button>} />}
          </CardBody>
        </Card>
      ) : (
        <Card>
          <CardHeader title="Documents" description="Open a document to see detected entities, dates and events" />
          <CardBody className="p-0">
            {docs.error ? <div className="p-5"><ErrorState message={docs.error} /></div>
              : docs.loading ? <div className="p-5"><SkeletonList /></div>
              : docs.data?.length ? <DocumentTable docs={docs.data} onChange={() => docs.reload(true)} />
              : <div className="p-5"><EmptyState title="No documents uploaded" /></div>}
          </CardBody>
        </Card>
      )}
    </>
  );
}
