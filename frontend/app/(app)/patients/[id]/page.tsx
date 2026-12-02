"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Activity, FileBarChart, GitBranch, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";
import { DocumentTable } from "@/components/documents/document-table";
import { Button } from "@/components/ui/button";
import {
  Badge, Card, CardBody, CardHeader, EmptyState, ErrorState, Label, PageHeader, Skeleton, SkeletonList, Textarea,
} from "@/components/ui/primitives";
import { useApi } from "@/hooks/use-api";
import { formatDateTime } from "@/lib/utils";
import { ApiError, api } from "@/services/api";
import { useAuth } from "@/services/auth";

export default function PatientDetailPage() {
  const { id } = useParams<{ id: string }>();
  const pid = Number(id);
  const router = useRouter();
  const { user } = useAuth();
  const patient = useApi(() => api.patient(pid), [pid]);
  const docs = useApi(() => api.documents({ patient_id: pid }), [pid]);
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => { if (patient.data) setNotes(patient.data.notes ?? ""); }, [patient.data]);

  // Poll while documents are being processed.
  const pending = docs.data?.some((d) => d.processing_status === "queued" || d.processing_status === "processing");
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(() => { docs.reload(true); patient.reload(true); }, 2500);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pending]);

  if (patient.error) return <ErrorState message={patient.error} />;
  if (patient.loading || !patient.data) return <div className="space-y-4"><Skeleton className="h-10 w-64" /><Skeleton className="h-48" /></div>;
  const p = patient.data;
  const canDelete = user?.role === "admin" || p.created_by === user?.id;

  const save = async () => {
    setSaving(true);
    try {
      patient.setData(await api.updatePatient(pid, { notes: notes || null }));
      toast.success("Patient details saved");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not save");
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    if (!window.confirm(`Permanently delete ${p.internal_patient_code}, all ${p.document_count} documents and all extracted events? This cannot be undone.`)) return;
    try {
      await api.deletePatient(pid);
      toast.success("Patient record deleted");
      router.replace("/patients");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not delete");
    }
  };

  return (
    <>
      <PageHeader
        title={p.internal_patient_code}
        description={<>Created {formatDateTime(p.created_at)} {p.is_synthetic && <Badge tone="amber" className="ml-2">Synthetic data</Badge>}</>}
        action={
          <div className="flex flex-wrap gap-2">
            <Button asChild variant="outline"><Link href={`/upload?patient=${pid}`}><Upload /> Upload</Link></Button>
            <Button asChild variant="outline"><Link href={`/relationships?patient=${pid}`}><GitBranch /> Relationships</Link></Button>
            <Button asChild variant="outline"><Link href={`/reports?patient=${pid}`}><FileBarChart /> Reports</Link></Button>
            <Button asChild><Link href={`/timeline?patient=${pid}`}><Activity /> Timeline</Link></Button>
          </div>
        }
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader title="Record details" />
          <CardBody className="space-y-4">
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div><dt className="text-xs text-muted">Documents</dt><dd className="text-lg font-semibold">{p.document_count}</dd></div>
              <div><dt className="text-xs text-muted">Extracted events</dt><dd className="text-lg font-semibold">{p.event_count}</dd></div>
            </dl>
            <div>
              <Label htmlFor="notes">Notes (non-identifying)</Label>
              <Textarea id="notes" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={1000} />
            </div>
            <div className="flex justify-between gap-2">
              <Button onClick={save} loading={saving} disabled={notes === (p.notes ?? "")}>Save</Button>
              {canDelete && <Button variant="ghost" onClick={remove} className="text-rose-700"><Trash2 /> Delete record</Button>}
            </div>
          </CardBody>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader title="Associated documents" description="Open a document to review its extracted entities and events." />
          <CardBody className="p-0">
            {docs.error ? <div className="p-5"><ErrorState message={docs.error} /></div>
              : docs.loading ? <div className="p-5"><SkeletonList rows={3} /></div>
              : docs.data?.length ? <DocumentTable docs={docs.data} showPatient={false} onChange={() => { docs.reload(true); patient.reload(true); }} />
              : <div className="p-5"><EmptyState title="No documents yet" action={<Button asChild size="sm"><Link href={`/upload?patient=${pid}`}><Upload /> Upload documents</Link></Button>} /></div>}
          </CardBody>
        </Card>
      </div>
    </>
  );
}
