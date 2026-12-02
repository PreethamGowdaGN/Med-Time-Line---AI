"use client";

import Link from "next/link";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, FileText, Loader2, UploadCloud, X, XCircle } from "lucide-react";
import { toast } from "sonner";
import { PatientPicker } from "@/components/layout/patient-picker";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, ErrorState, PageHeader, StatusBadge } from "@/components/ui/primitives";
import { usePatientParam } from "@/hooks/use-api";
import { cn, formatBytes } from "@/lib/utils";
import { ApiError, api, uploadDocuments } from "@/services/api";
import type { DocumentSummary } from "@/types";

const ALLOWED = ["pdf", "docx", "txt"];
const MAX_MB = 15;
const MAX_FILES = 20;

interface Pending { file: File; error: string | null; preview: string | null }

function ext(name: string) {
  return name.includes(".") ? name.split(".").pop()!.toLowerCase() : "";
}

function UploadInner() {
  const [patientId, setPatientId] = usePatientParam();
  const [files, setFiles] = useState<Pending[]>([]);
  const [dragging, setDragging] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [uploaded, setUploaded] = useState<DocumentSummary[]>([]);
  const [rejected, setRejected] = useState<{ filename: string; reason: string }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [previewIdx, setPreviewIdx] = useState<number | null>(null);

  const addFiles = async (list: FileList | File[]) => {
    const next: Pending[] = [];
    for (const file of Array.from(list)) {
      let err: string | null = null;
      if (!ALLOWED.includes(ext(file.name))) err = "Only PDF, DOCX and TXT files are accepted";
      else if (file.size > MAX_MB * 1024 * 1024) err = `Larger than ${MAX_MB} MB`;
      else if (file.size === 0) err = "File is empty";
      const preview = !err && ext(file.name) === "txt" ? (await file.slice(0, 1500).text()) : null;
      next.push({ file, error: err, preview });
    }
    setFiles((prev) => [...prev, ...next].slice(0, MAX_FILES));
  };

  // Poll processing status of uploaded documents until they finish.
  useEffect(() => {
    const active = uploaded.filter((d) => d.processing_status === "queued" || d.processing_status === "processing");
    if (!active.length) return;
    const t = setInterval(async () => {
      const updates = await Promise.all(active.map((d) => api.documentStatus(d.id).catch(() => null)));
      setUploaded((prev) => prev.map((d) => {
        const u = updates.find((x) => x?.document_id === d.id);
        return u ? { ...d, processing_status: u.processing_status, error_message: u.error_message } : d;
      }));
    }, 2000);
    return () => clearInterval(t);
  }, [uploaded]);

  const valid = files.filter((f) => !f.error);

  const submit = async () => {
    if (!patientId) { setError("Select the patient these documents belong to."); return; }
    if (!valid.length) { setError("Add at least one valid file."); return; }
    setError(null);
    setProgress(0);
    try {
      const res = await uploadDocuments(patientId, valid.map((f) => f.file), setProgress);
      setUploaded((prev) => [...res.uploaded, ...prev]);
      setRejected(res.rejected);
      setFiles([]);
      setPreviewIdx(null);
      if (res.uploaded.length) toast.success(`${res.uploaded.length} document(s) uploaded — processing started`);
      if (res.rejected.length) toast.error(`${res.rejected.length} file(s) rejected by the server`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Upload failed");
    } finally {
      setProgress(null);
    }
  };

  const preview = previewIdx !== null ? files[previewIdx] : null;
  const previewFile = preview?.file ?? null;
  const previewUrl = useMemo(
    () => (previewFile && ext(previewFile.name) === "pdf" ? URL.createObjectURL(previewFile) : null),
    [previewFile],
  );
  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl); }, [previewUrl]);

  return (
    <>
      <PageHeader title="Upload documents" description="PDF (including scanned), DOCX or TXT · up to 15 MB each · max 20 files per upload." />
      <Card className="mb-6"><CardBody><PatientPicker value={patientId} onChange={setPatientId} /></CardBody></Card>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-4 lg:col-span-3">
          <div
            role="button"
            tabIndex={0}
            aria-label="Choose files or drop them here"
            onClick={() => inputRef.current?.click()}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => { e.preventDefault(); setDragging(false); addFiles(e.dataTransfer.files); }}
            className={cn(
              "flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-14 text-center transition-colors",
              dragging ? "border-brand-400 bg-brand-50" : "border-line bg-white hover:border-brand-300",
            )}
          >
            <UploadCloud className="mb-3 size-10 text-brand-500" />
            <p className="font-medium">Drag and drop documents here</p>
            <p className="mt-1 text-sm text-muted">or click to browse</p>
            <input ref={inputRef} type="file" multiple accept=".pdf,.docx,.txt" className="hidden"
              onChange={(e) => { if (e.target.files) addFiles(e.target.files); e.target.value = ""; }} />
          </div>

          {files.length > 0 && (
            <Card>
              <CardHeader title={`Selected files (${valid.length} valid)`} />
              <ul className="divide-y divide-line">
                {files.map((f, i) => (
                  <li key={i} className="flex items-center gap-3 px-5 py-3">
                    <FileText className={cn("size-5 shrink-0", f.error ? "text-rose-500" : "text-brand-500")} />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{f.file.name}</p>
                      <p className={cn("text-xs", f.error ? "text-rose-700" : "text-muted")}>{f.error ?? formatBytes(f.file.size)}</p>
                    </div>
                    {!f.error && ext(f.file.name) !== "docx" && (
                      <Button size="sm" variant="ghost" onClick={() => setPreviewIdx(i)}>Preview</Button>
                    )}
                    <button aria-label={`Remove ${f.file.name}`} className="rounded p-1 text-muted hover:bg-slate-100"
                      onClick={() => { setFiles((p) => p.filter((_, j) => j !== i)); setPreviewIdx(null); }}>
                      <X className="size-4" />
                    </button>
                  </li>
                ))}
              </ul>
              <div className="space-y-3 border-t border-line p-5">
                {progress !== null && (
                  <div>
                    <div className="mb-1 flex justify-between text-xs text-muted"><span>Uploading…</span><span>{Math.round(progress * 100)}%</span></div>
                    <div className="h-2 overflow-hidden rounded-full bg-brand-50" role="progressbar" aria-valuenow={Math.round(progress * 100)} aria-valuemin={0} aria-valuemax={100}>
                      <div className="h-full rounded-full bg-brand-500 transition-all" style={{ width: `${progress * 100}%` }} />
                    </div>
                  </div>
                )}
                {error && <ErrorState message={error} />}
                <Button onClick={submit} loading={progress !== null} disabled={!valid.length}>Upload and process {valid.length || ""} file(s)</Button>
              </div>
            </Card>
          )}
          {!files.length && error && <ErrorState message={error} />}
        </div>

        <div className="space-y-4 lg:col-span-2">
          {preview && (
            <Card>
              <CardHeader title="Preview" description={preview.file.name} action={<button onClick={() => setPreviewIdx(null)} aria-label="Close preview"><X className="size-4" /></button>} />
              <CardBody>
                {previewUrl ? <iframe src={previewUrl} title="PDF preview" className="h-96 w-full rounded-lg border border-line" />
                  : <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-xs">{preview.preview}</pre>}
              </CardBody>
            </Card>
          )}
          <Card>
            <CardHeader title="Processing status" description="Updates automatically" />
            <CardBody className="p-0">
              {uploaded.length === 0 && rejected.length === 0 ? (
                <p className="px-5 py-6 text-sm text-muted">Uploaded documents will appear here.</p>
              ) : (
                <ul className="divide-y divide-line">
                  {uploaded.map((d) => (
                    <li key={d.id} className="flex items-center gap-3 px-5 py-3">
                      {d.processing_status === "completed" ? <CheckCircle2 className="size-4 text-emerald-600" />
                        : d.processing_status === "failed" ? <XCircle className="size-4 text-rose-600" />
                        : <Loader2 className="size-4 animate-spin text-brand-500" />}
                      <div className="min-w-0 flex-1">
                        <Link href={`/documents/${d.id}`} className="block truncate text-sm font-medium text-brand-700 hover:underline">{d.filename}</Link>
                        {d.error_message && <p className="text-xs text-rose-700">{d.error_message}</p>}
                      </div>
                      <StatusBadge status={d.processing_status} />
                    </li>
                  ))}
                  {rejected.map((r, i) => (
                    <li key={`r${i}`} className="flex items-center gap-3 px-5 py-3">
                      <XCircle className="size-4 text-rose-600" />
                      <div><p className="text-sm font-medium">{r.filename}</p><p className="text-xs text-rose-700">{r.reason}</p></div>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
        </div>
      </div>
    </>
  );
}

export default function UploadPage() {
  return <Suspense><UploadInner /></Suspense>;
}
