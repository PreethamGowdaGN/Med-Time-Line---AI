"use client";

import Link from "next/link";
import { useState } from "react";
import { Plus, Search, Users } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Badge, Card, CardBody, CardHeader, EmptyState, ErrorState, Input, Label, PageHeader, SkeletonList, Textarea,
} from "@/components/ui/primitives";
import { useApi } from "@/hooks/use-api";
import { formatDateTime } from "@/lib/utils";
import { ApiError, api } from "@/services/api";

const CODE_RE = /^[A-Za-z0-9][A-Za-z0-9_-]{2,63}$/;

export default function PatientsPage() {
  const [q, setQ] = useState("");
  const { data, error, loading, reload } = useApi(() => api.patients(q || undefined), [q]);
  const [showForm, setShowForm] = useState(false);
  const [code, setCode] = useState("");
  const [notes, setNotes] = useState("");
  const [synthetic, setSynthetic] = useState(true);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!CODE_RE.test(code)) {
      setFormError("Use 3–64 letters, digits, '-' or '_' (e.g. PT-2024-0007). Do not use names or ID numbers.");
      return;
    }
    setBusy(true);
    setFormError(null);
    try {
      await api.createPatient({ internal_patient_code: code, notes: notes || undefined, is_synthetic: synthetic });
      toast.success(`Patient record ${code} created`);
      setCode(""); setNotes(""); setShowForm(false);
      reload();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Could not create the record");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Patient records"
        description="Patients are identified by internal codes only — avoid storing names or other personal identifiers."
        action={<Button onClick={() => setShowForm((s) => !s)}><Plus /> New patient record</Button>}
      />

      {showForm && (
        <Card className="mb-6">
          <CardHeader title="Create patient record" />
          <CardBody>
            <form onSubmit={create} className="grid gap-4 md:grid-cols-2" noValidate>
              <div>
                <Label htmlFor="code">Internal patient code</Label>
                <Input id="code" value={code} onChange={(e) => setCode(e.target.value.trim())} placeholder="PT-2024-0007" required />
              </div>
              <div className="flex items-end">
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={synthetic} onChange={(e) => setSynthetic(e.target.checked)} className="size-4 accent-brand-600" />
                  Synthetic / demonstration record
                </label>
              </div>
              <div className="md:col-span-2">
                <Label htmlFor="notes">Notes (optional, non-identifying)</Label>
                <Textarea id="notes" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={1000} />
              </div>
              {formError && <div className="md:col-span-2"><ErrorState message={formError} /></div>}
              <div className="flex gap-2 md:col-span-2">
                <Button type="submit" loading={busy}>Create record</Button>
                <Button type="button" variant="outline" onClick={() => setShowForm(false)}>Cancel</Button>
              </div>
            </form>
          </CardBody>
        </Card>
      )}

      <Card>
        <CardHeader
          title="Accessible records"
          action={
            <div className="relative w-56">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
              <Input aria-label="Search by code" className="h-9 pl-9" placeholder="Search code…" value={q} onChange={(e) => setQ(e.target.value)} />
            </div>
          }
        />
        <CardBody className="p-0">
          {error ? <div className="p-5"><ErrorState message={error} onRetry={() => reload()} /></div>
            : loading ? <div className="p-5"><SkeletonList /></div>
            : data && data.length ? (
              <ul className="divide-y divide-line">
                {data.map((p) => (
                  <li key={p.id}>
                    <Link href={`/patients/${p.id}`} className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 hover:bg-slate-50">
                      <div className="flex items-center gap-3">
                        <span className="flex size-9 items-center justify-center rounded-xl bg-brand-50 text-brand-600"><Users className="size-4" /></span>
                        <div>
                          <p className="font-medium">{p.internal_patient_code} {p.is_synthetic && <Badge tone="amber">Synthetic</Badge>}</p>
                          <p className="text-xs text-muted">Created {formatDateTime(p.created_at)}</p>
                        </div>
                      </div>
                      <div className="flex gap-4 text-sm text-muted">
                        <span><strong className="text-ink">{p.document_count}</strong> documents</span>
                        <span><strong className="text-ink">{p.event_count}</strong> events</span>
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="p-5">
                <EmptyState title={q ? "No matching records" : "No patient records yet"} description="Create a record, then upload that patient's documents."
                  action={!q && <Button size="sm" onClick={() => setShowForm(true)}><Plus /> New patient record</Button>} />
              </div>
            )}
        </CardBody>
      </Card>
    </>
  );
}
