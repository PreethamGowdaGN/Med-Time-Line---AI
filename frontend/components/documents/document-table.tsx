"use client";

import Link from "next/link";
import { useState } from "react";
import { AlertCircle, Download, RefreshCw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/primitives";
import { formatBytes, formatDateTime } from "@/lib/utils";
import { ApiError, api } from "@/services/api";
import type { DocumentSummary } from "@/types";

export function DocumentTable({ docs, onChange, showPatient = true }: { docs: DocumentSummary[]; onChange: () => void; showPatient?: boolean }) {
  const [busy, setBusy] = useState<number | null>(null);

  const reprocess = async (d: DocumentSummary) => {
    setBusy(d.id);
    try {
      await api.processDocument(d.id);
      toast.success(`Processing ${d.filename}`);
      onChange();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not start processing");
    } finally {
      setBusy(null);
    }
  };

  const remove = async (d: DocumentSummary) => {
    if (!window.confirm(`Delete ${d.filename}? The file, its extracted text and its events are permanently removed.`)) return;
    setBusy(d.id);
    try {
      await api.deleteDocument(d.id);
      toast.success("Document deleted");
      onChange();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not delete");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-left text-xs text-muted">
          <tr className="border-b border-line">
            <th className="px-5 py-2.5 font-medium">Document</th>
            {showPatient && <th className="px-5 py-2.5 font-medium">Patient</th>}
            <th className="px-5 py-2.5 font-medium">Status</th>
            <th className="px-5 py-2.5 font-medium">Pages</th>
            <th className="px-5 py-2.5 font-medium">Uploaded</th>
            <th className="px-5 py-2.5 font-medium"><span className="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody>
          {docs.map((d) => (
            <tr key={d.id} className="border-b border-line last:border-0 hover:bg-slate-50">
              <td className="px-5 py-3">
                <Link href={`/documents/${d.id}`} className="font-medium text-brand-700 hover:underline">{d.filename}</Link>
                <p className="text-xs text-muted">{d.file_type.toUpperCase()} · {formatBytes(d.size_bytes)}</p>
              </td>
              {showPatient && <td className="px-5 py-3">{d.patient_code}</td>}
              <td className="px-5 py-3">
                <StatusBadge status={d.processing_status} />
                {d.error_message && <p className="mt-1 flex max-w-xs items-start gap-1 text-xs text-rose-700"><AlertCircle className="mt-0.5 size-3 shrink-0" />{d.error_message}</p>}
              </td>
              <td className="px-5 py-3 text-muted">{d.page_count ?? "—"}</td>
              <td className="px-5 py-3 text-muted">{formatDateTime(d.created_at)}</td>
              <td className="px-5 py-3">
                <div className="flex justify-end gap-1">
                  <Button variant="ghost" size="icon" asChild title="Open original (audited)">
                    <a href={api.documentFileUrl(d.id)} target="_blank" rel="noreferrer" aria-label={`Open original ${d.filename}`}><Download /></a>
                  </Button>
                  <Button variant="ghost" size="icon" title="Re-run processing" aria-label={`Reprocess ${d.filename}`}
                    disabled={d.processing_status === "queued" || d.processing_status === "processing"} loading={busy === d.id} onClick={() => reprocess(d)}>
                    {busy !== d.id && <RefreshCw />}
                  </Button>
                  <Button variant="ghost" size="icon" title="Delete document" aria-label={`Delete ${d.filename}`} onClick={() => remove(d)} disabled={busy === d.id}>
                    <Trash2 className="text-rose-600" />
                  </Button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
