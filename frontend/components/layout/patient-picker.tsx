"use client";

import Link from "next/link";
import { useEffect } from "react";
import { Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState, Select, Skeleton } from "@/components/ui/primitives";
import { useApi } from "@/hooks/use-api";
import { api } from "@/services/api";

/** Selects the current patient; auto-selects when exactly one record is accessible. */
export function PatientPicker({ value, onChange }: { value: number | null; onChange: (id: number | null) => void }) {
  const { data, loading } = useApi(() => api.patients(), []);

  useEffect(() => {
    if (data && value === null && data.length === 1) onChange(data[0].id);
  }, [data, value, onChange]);

  if (loading) return <Skeleton className="h-10 w-64" />;
  if (!data?.length) {
    return (
      <EmptyState icon={<Users className="size-5" />} title="No patient records" description="Create a patient record first."
        action={<Button asChild size="sm"><Link href="/patients">Go to patient records</Link></Button>} />
    );
  }
  return (
    <div className="flex items-center gap-2">
      <label htmlFor="patient-picker" className="text-sm text-muted">Patient</label>
      <Select id="patient-picker" className="w-64" value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
        <option value="">Select a patient…</option>
        {data.map((p) => (
          <option key={p.id} value={p.id}>{p.internal_patient_code}{p.is_synthetic ? " (synthetic)" : ""} — {p.event_count} events</option>
        ))}
      </Select>
    </div>
  );
}
