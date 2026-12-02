"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { AlertTriangle, Check, Copy, X } from "lucide-react";
import { toast } from "sonner";
import { PatientPicker } from "@/components/layout/patient-picker";
import { REL_COLORS, RelationshipGraph } from "@/components/timeline/relationship-graph";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardBody, CardHeader, EmptyState, ErrorState, PageHeader, Skeleton, StatusBadge } from "@/components/ui/primitives";
import { useApi, usePatientParam } from "@/hooks/use-api";
import { EVENT_LABELS, formatEventDate } from "@/lib/utils";
import { ApiError, api } from "@/services/api";

const REL_HELP: Record<string, string> = {
  BEFORE: "Source ends before target starts",
  AFTER: "Source starts after target ends",
  DURING: "Source lies within target's date interval",
  OVERLAPS: "Date intervals partly overlap",
  EQUAL: "Same date interval",
  UNKNOWN: "Not enough evidence",
};

function RelationshipsInner() {
  const [patientId, setPatientId] = usePatientParam();
  const g = useApi(patientId ? () => api.relationships(patientId) : null, [patientId]);
  const [edgeId, setEdgeId] = useState<number | null>(null);
  const [nodeId, setNodeId] = useState<number | null>(null);
  const [busy, setBusy] = useState<number | null>(null);

  const node = (id: number) => g.data?.nodes.find((n) => n.id === id);
  const edge = g.data?.edges.find((e) => e.id === edgeId);
  const selectedNode = nodeId ? node(nodeId) : null;

  const review = async (id: number, status: "confirmed" | "rejected") => {
    setBusy(id);
    try {
      await api.reviewDuplicate(id, status);
      toast.success(status === "confirmed" ? "Marked as duplicate — the copy is hidden from the timeline" : "Kept as separate events");
      g.reload(true);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not save review");
    } finally {
      setBusy(null);
    }
  };

  const describe = (id: number) => {
    const n = node(id);
    return n ? `${EVENT_LABELS[n.event_type]} · ${formatEventDate(n.event_date, n.date_precision)} · ${n.document_filename}` : `Event #${id} (hidden)`;
  };

  return (
    <>
      <PageHeader title="Relationship analysis" description="Temporal relations between events. Solid lines come from comparing normalised dates; dashed, animated lines come from explicit wording such as “after the surgery”." />
      <Card className="mb-6"><CardBody><PatientPicker value={patientId} onChange={(id) => { setPatientId(id); setEdgeId(null); setNodeId(null); }} /></CardBody></Card>

      {!patientId ? null : g.error ? <ErrorState message={g.error} onRetry={() => g.reload()} /> : g.loading || !g.data ? <Skeleton className="h-[560px]" /> : (
        <div className="grid gap-6 xl:grid-cols-4">
          <div className="space-y-3 xl:col-span-3">
            {g.data.nodes.length ? (
              <RelationshipGraph graph={g.data} onSelectEdge={(id) => { setEdgeId(id); setNodeId(null); }} onSelectNode={(id) => { setNodeId(id); setEdgeId(null); }} />
            ) : <EmptyState title="No events to relate" description="Process documents for this patient first." />}
            <div className="flex flex-wrap gap-3 text-xs text-muted">
              {Object.entries(REL_HELP).map(([k, v]) => (
                <span key={k} className="flex items-center gap-1.5"><span className="h-0.5 w-5" style={{ background: REL_COLORS[k] }} /> <strong style={{ color: REL_COLORS[k] }}>{k}</strong> {v}</span>
              ))}
              <span>· Dashed node border = no known date</span>
            </div>
          </div>

          <div className="space-y-4">
            <Card>
              <CardHeader title="Details" />
              <CardBody className="text-sm">
                {edge ? (
                  <div className="space-y-3">
                    <Badge tone="blue">{edge.relationship_type}</Badge>
                    <p><span className="text-muted">Source:</span> {describe(edge.source)}</p>
                    <p><span className="text-muted">Target:</span> {describe(edge.target)}</p>
                    <p><span className="text-muted">Evidence:</span> {edge.evidence}</p>
                    <p className="text-xs text-muted">Method: {edge.method === "explicit_text" ? "explicit temporal wording in the source" : "comparison of normalised dates"}</p>
                  </div>
                ) : selectedNode ? (
                  <div className="space-y-2">
                    <p className="font-medium">{selectedNode.title}</p>
                    <p className="text-muted">{describe(selectedNode.id)}</p>
                    <StatusBadge status={selectedNode.verification_status} />
                    <p className="text-xs text-muted">{g.data.edges.filter((e) => e.source === selectedNode.id || e.target === selectedNode.id).length} relationship(s)</p>
                    <Link href={`/timeline?patient=${patientId}`} className="text-xs font-medium text-brand-700 hover:underline">View in timeline</Link>
                  </div>
                ) : <p className="text-muted">Select a node or an edge to see its evidence.</p>}
              </CardBody>
            </Card>

            {g.data.conflicts.length > 0 && (
              <Card className="border-rose-200">
                <CardHeader title={<span className="flex items-center gap-2 text-rose-800"><AlertTriangle className="size-4" /> Conflicts</span>} />
                <CardBody className="space-y-2 text-sm text-rose-800">{g.data.conflicts.map((c, i) => <p key={i}>{c.message}</p>)}</CardBody>
              </Card>
            )}

            <Card>
              <CardHeader title={<span className="flex items-center gap-2"><Copy className="size-4" /> Possible duplicates</span>} description="Proposed by semantic similarity — never merged automatically" />
              <CardBody className="space-y-3">
                {g.data.duplicates.length === 0 ? <p className="text-sm text-muted">No duplicate candidates.</p> : g.data.duplicates.map((d) => (
                  <div key={d.id} className="rounded-lg border border-line p-3 text-xs">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="font-medium">Similarity {(d.similarity * 100).toFixed(0)}%</span>
                      {d.date_conflict && <Badge tone="red">Different dates</Badge>}
                      {d.status !== "pending" && <Badge tone={d.status === "confirmed" ? "violet" : "slate"}>{d.status}</Badge>}
                    </div>
                    <p>A: {describe(d.event_a_id)}</p>
                    <p>B: {describe(d.event_b_id)}</p>
                    <p className="mt-1 text-[10px] text-muted">{d.method}</p>
                    {d.status === "pending" && (
                      <div className="mt-2 flex gap-2">
                        <Button size="sm" variant="secondary" loading={busy === d.id} onClick={() => review(d.id, "confirmed")}><Check /> Same event</Button>
                        <Button size="sm" variant="ghost" disabled={busy === d.id} onClick={() => review(d.id, "rejected")}><X /> Different</Button>
                      </div>
                    )}
                  </div>
                ))}
              </CardBody>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}

export default function RelationshipsPage() {
  return <Suspense><RelationshipsInner /></Suspense>;
}
