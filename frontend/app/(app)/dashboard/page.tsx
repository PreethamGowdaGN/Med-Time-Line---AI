"use client";

import Link from "next/link";
import { AlertCircle, CheckCircle2, FileStack, Hourglass, ListChecks, Upload, Users } from "lucide-react";
import { EventsByTypeChart } from "@/components/charts/events-by-type";
import { Button } from "@/components/ui/button";
import {
  Card, CardBody, CardHeader, EmptyState, ErrorState, PageHeader, Skeleton, SkeletonList, StatusBadge,
} from "@/components/ui/primitives";
import { useApi } from "@/hooks/use-api";
import { formatDateTime } from "@/lib/utils";
import { api } from "@/services/api";
import { useAuth } from "@/services/auth";

export default function DashboardPage() {
  const { user } = useAuth();
  const { data, error, loading, reload } = useApi(() => api.dashboard(), []);

  const stats = data && [
    { label: "Uploaded documents", value: data.total_documents, icon: FileStack, href: "/events" },
    { label: "Extracted events", value: data.total_events, icon: CheckCircle2, href: "/timeline" },
    { label: "Awaiting processing", value: data.documents_awaiting_processing, icon: Hourglass, href: "/events" },
    { label: "Events to verify", value: data.events_requiring_verification, icon: ListChecks, href: "/events" },
  ];

  return (
    <>
      <PageHeader
        title={`Welcome, ${user?.name ?? ""}`}
        description="Overview of the records you are authorised to access."
        action={<Button asChild><Link href="/upload"><Upload /> Upload documents</Link></Button>}
      />
      {error && <div className="mb-6"><ErrorState message={error} onRetry={() => reload()} /></div>}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {loading || !stats
          ? Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28" />)
          : stats.map(({ label, value, icon: Icon, href }) => (
              <Link key={label} href={href}>
                <Card className="p-5 transition-shadow hover:shadow-md">
                  <div className="flex items-center justify-between">
                    <p className="text-sm text-muted">{label}</p>
                    <Icon className="size-4 text-brand-500" aria-hidden />
                  </div>
                  <p className="mt-3 text-3xl font-semibold tabular-nums">{value}</p>
                </Card>
              </Link>
            ))}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader title="Extracted events by category" description="Counts from the database, all accessible patients" />
          <CardBody>
            {loading ? <Skeleton className="h-64" /> : data && data.total_events > 0 ? (
              <EventsByTypeChart data={data.events_by_type} />
            ) : (
              <EmptyState title="No events yet" description="Upload and process documents to extract medical events." />
            )}
          </CardBody>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader title="Recent patient records" action={<Link href="/patients" className="text-xs font-medium text-brand-700 hover:underline">View all</Link>} />
          <CardBody className="p-2">
            {loading ? <div className="p-3"><SkeletonList rows={3} /></div> : data?.recent_patients.length ? (
              <ul>
                {data.recent_patients.map((p) => (
                  <li key={p.id}>
                    <Link href={`/patients/${p.id}`} className="flex items-center justify-between rounded-lg px-3 py-2.5 hover:bg-brand-50">
                      <span className="flex items-center gap-2 text-sm font-medium">
                        <Users className="size-4 text-brand-500" /> {p.internal_patient_code}
                        {p.is_synthetic && <span className="text-[10px] font-normal text-amber-700">synthetic</span>}
                      </span>
                      <span className="text-xs text-muted">{p.document_count} docs · {p.event_count} events</span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="p-3"><EmptyState title="No patient records" action={<Button asChild size="sm"><Link href="/patients">Create a record</Link></Button>} /></div>
            )}
          </CardBody>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader title="Recently processed documents" />
        <CardBody className="p-0">
          {loading ? <div className="p-5"><SkeletonList rows={3} /></div> : data?.recent_documents.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-muted">
                  <tr className="border-b border-line">
                    <th className="px-5 py-2.5 font-medium">Document</th>
                    <th className="px-5 py-2.5 font-medium">Patient</th>
                    <th className="px-5 py-2.5 font-medium">Status</th>
                    <th className="px-5 py-2.5 font-medium">Uploaded</th>
                  </tr>
                </thead>
                <tbody>
                  {data.recent_documents.map((d) => (
                    <tr key={d.id} className="border-b border-line last:border-0 hover:bg-slate-50">
                      <td className="px-5 py-3"><Link href={`/documents/${d.id}`} className="font-medium text-brand-700 hover:underline">{d.filename}</Link></td>
                      <td className="px-5 py-3">{d.patient_code}</td>
                      <td className="px-5 py-3">
                        <span className="inline-flex items-center gap-1.5"><StatusBadge status={d.processing_status} />
                          {d.error_message && <AlertCircle className="size-3.5 text-rose-600" aria-label={d.error_message} />}</span>
                      </td>
                      <td className="px-5 py-3 text-muted">{formatDateTime(d.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-5"><EmptyState title="No documents uploaded" /></div>
          )}
        </CardBody>
      </Card>
    </>
  );
}
