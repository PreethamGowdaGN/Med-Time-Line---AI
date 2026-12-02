"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { FileDown, FileSpreadsheet, Info, Printer } from "lucide-react";
import { PatientPicker } from "@/components/layout/patient-picker";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardBody, CardHeader, ErrorState, PageHeader, SkeletonList, StatusBadge } from "@/components/ui/primitives";
import { useApi, usePatientParam } from "@/hooks/use-api";
import { api } from "@/services/api";

function ReportsInner() {
  const [patientId, setPatientId] = usePatientParam();
  const [includeUnverified, setIncludeUnverified] = useState(false);
  const [verifiedOnlyExport, setVerifiedOnlyExport] = useState(false);
  const s = useApi(patientId ? () => api.summary(patientId, includeUnverified) : null, [patientId, includeUnverified]);

  return (
    <>
      <PageHeader title="Reports" description="Medical history summary and exports for authorised users. Every export is recorded in the audit log." />
      <Card className="no-print mb-6"><CardBody><PatientPicker value={patientId} onChange={setPatientId} /></CardBody></Card>

      {patientId && (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="no-print h-fit lg:order-2">
            <CardHeader title="Export" />
            <CardBody className="space-y-3">
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="size-4 accent-brand-600" checked={verifiedOnlyExport} onChange={(e) => setVerifiedOnlyExport(e.target.checked)} />
                Only verified / corrected events
              </label>
              <Button asChild className="w-full justify-start" variant="outline">
                <a href={api.exportUrl(patientId, "pdf", verifiedOnlyExport)} download><FileDown /> Source-linked timeline (PDF)</a>
              </Button>
              <Button asChild className="w-full justify-start" variant="outline">
                <a href={api.exportUrl(patientId, "csv", verifiedOnlyExport)} download><FileSpreadsheet /> Extracted events (CSV)</a>
              </Button>
              <Button asChild className="w-full justify-start" variant="outline">
                <Link href={`/timeline?patient=${patientId}`}><Printer /> Print timeline</Link>
              </Button>
              <Button className="w-full justify-start" variant="ghost" onClick={() => window.print()}><Printer /> Print this summary</Button>
              <p className="text-xs text-muted">The PDF quotes each event&apos;s source passage with document name, page and a link back to the passage in MedTimeline.</p>
            </CardBody>
          </Card>

          <Card className="lg:order-1 lg:col-span-2">
            <CardHeader
              title={<span className="flex items-center gap-2">Medical history summary {s.data?.is_synthetic && <Badge tone="amber">Synthetic data</Badge>}</span>}
              description={s.data ? `Patient ${s.data.patient_code}` : undefined}
              action={
                <label className="no-print flex items-center gap-2 text-xs">
                  <input type="checkbox" className="size-4 accent-brand-600" checked={includeUnverified} onChange={(e) => setIncludeUnverified(e.target.checked)} />
                  Include unverified events
                </label>
              }
            />
            <CardBody className="space-y-6">
              {s.error ? <ErrorState message={s.error} /> : s.loading || !s.data ? <SkeletonList rows={5} /> : (
                <>
                  <p className="flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900"><Info className="mt-0.5 size-3.5 shrink-0" />{s.data.disclaimer}</p>
                  {!includeUnverified && s.data.events_excluded_unverified > 0 && (
                    <p className="text-xs text-muted">
                      {s.data.events_excluded_unverified} event(s) awaiting verification are not included.{" "}
                      <Link href="/events" className="font-medium text-brand-700 hover:underline">Review them</Link>.
                    </p>
                  )}
                  {s.data.sections.map((sec) => (
                    <section key={sec.key} className="print-break">
                      <h3 className="mb-2 text-sm font-semibold">{sec.label} <span className="font-normal text-muted">({sec.items.length})</span></h3>
                      {sec.items.length === 0 ? <p className="text-sm text-muted">None recorded.</p> : (
                        <ul className="space-y-2">
                          {sec.items.map((it) => (
                            <li key={it.event_id} className="rounded-lg border border-line px-3 py-2 text-sm">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-medium text-brand-700">{it.date_display}</span>
                                <span className="font-medium">{it.title}</span>
                                {it.verification_status === "pending" && <StatusBadge status="pending" />}
                              </div>
                              <p className="mt-1 text-xs text-muted">“{it.passage}” — {it.document}, p.{it.page}</p>
                            </li>
                          ))}
                        </ul>
                      )}
                    </section>
                  ))}
                </>
              )}
            </CardBody>
          </Card>
        </div>
      )}
    </>
  );
}

export default function ReportsPage() {
  return <Suspense><ReportsInner /></Suspense>;
}
