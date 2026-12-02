"use client";

import { useState } from "react";
import { Brain, ShieldCheck, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardBody, CardHeader, ErrorState, PageHeader, Select, SkeletonList } from "@/components/ui/primitives";
import { useApi } from "@/hooks/use-api";
import { formatDateTime } from "@/lib/utils";
import { ApiError, api } from "@/services/api";
import { useAuth } from "@/services/auth";

function NlpStatusCard() {
  const s = useApi(() => api.nlpStatus(), []);
  return (
    <Card>
      <CardHeader title={<span className="flex items-center gap-2"><Brain className="size-4 text-brand-600" /> NLP configuration</span>} description="Set on the server through environment variables" />
      <CardBody className="text-sm">
        {s.error ? <ErrorState message={s.error} /> : !s.data ? <SkeletonList rows={2} /> : (
          <dl className="grid gap-3 sm:grid-cols-2">
            <div><dt className="text-xs text-muted">Mode</dt><dd>{s.data.nlp_mode === "biobert" ? <Badge tone="blue">BioBERT</Badge> : <Badge tone="amber">Lexicon only (development)</Badge>}</dd></div>
            <div><dt className="text-xs text-muted">Base language model</dt><dd className="font-mono text-xs">{s.data.base_model}</dd></div>
            <div><dt className="text-xs text-muted">NER checkpoints</dt><dd className="font-mono text-xs">{s.data.ner_models.join(", ")}</dd></div>
            <div><dt className="text-xs text-muted">Loaded in this server process</dt><dd className="text-xs">{s.data.ner_loaded.length ? s.data.ner_loaded.join(", ") : "Not loaded yet (loads on first document)"}</dd></div>
            <div><dt className="text-xs text-muted">Duplicate detection</dt><dd className="font-mono text-xs">{s.data.sbert_model}</dd></div>
          </dl>
        )}
        {s.data?.nlp_mode === "lexicon" && (
          <p className="mt-4 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">Lexicon mode uses term lists and rules only — no model. Set NLP_MODE=biobert on the server for BioBERT extraction.</p>
        )}
      </CardBody>
    </Card>
  );
}

function AdminPanel() {
  const { user } = useAuth();
  const users = useApi(() => api.users(), []);
  const patients = useApi(() => api.patients(), []);
  const logs = useApi(() => api.auditLogs(), []);
  const [grantPatient, setGrantPatient] = useState("");
  const [grantUser, setGrantUser] = useState("");
  const access = useApi(grantPatient ? () => api.patientAccess(Number(grantPatient)) : null, [grantPatient]);

  const update = async (id: number, body: { role?: string; is_active?: boolean }) => {
    try {
      const u = await api.updateUser(id, body);
      users.setData((prev) => (prev ?? []).map((x) => (x.id === u.id ? u : x)));
      toast.success("User updated");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not update user");
    }
  };

  const grant = async () => {
    try {
      await api.grantAccess(Number(grantPatient), Number(grantUser));
      toast.success("Access granted");
      access.reload(true);
      logs.reload(true);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not grant access");
    }
  };

  const revoke = async (uid: number) => {
    try {
      await api.revokeAccess(Number(grantPatient), uid);
      toast.success("Access revoked");
      access.reload(true);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not revoke access");
    }
  };

  return (
    <>
      <Card>
        <CardHeader title={<span className="flex items-center gap-2"><ShieldCheck className="size-4 text-brand-600" /> Users and roles</span>} />
        <CardBody className="p-0">
          {users.error ? <div className="p-5"><ErrorState message={users.error} /></div> : !users.data ? <div className="p-5"><SkeletonList rows={2} /></div> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-muted"><tr className="border-b border-line"><th className="px-5 py-2">User</th><th className="px-5 py-2">Role</th><th className="px-5 py-2">Status</th><th className="px-5 py-2">Joined</th></tr></thead>
                <tbody>
                  {users.data.map((u) => (
                    <tr key={u.id} className="border-b border-line last:border-0">
                      <td className="px-5 py-3"><p className="font-medium">{u.name}{u.id === user?.id && " (you)"}</p><p className="text-xs text-muted">{u.email}</p></td>
                      <td className="px-5 py-3">
                        <Select aria-label={`Role for ${u.name}`} className="h-8 w-48 text-xs" value={u.role} onChange={(e) => update(u.id, { role: e.target.value })}>
                          <option value="professional">Healthcare professional</option>
                          <option value="admin">Administrator</option>
                        </Select>
                      </td>
                      <td className="px-5 py-3">
                        <Button size="sm" variant={u.is_active ? "outline" : "secondary"} onClick={() => update(u.id, { is_active: !u.is_active })}>
                          {u.is_active ? "Deactivate" : "Activate"}
                        </Button>
                      </td>
                      <td className="px-5 py-3 text-xs text-muted">{formatDateTime(u.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader title={<span className="flex items-center gap-2"><UserPlus className="size-4 text-brand-600" /> Patient access</span>} description="Professionals see the records they created plus records granted here." />
        <CardBody className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <Select aria-label="Patient" className="w-56" value={grantPatient} onChange={(e) => setGrantPatient(e.target.value)}>
              <option value="">Select patient…</option>
              {patients.data?.map((p) => <option key={p.id} value={p.id}>{p.internal_patient_code}</option>)}
            </Select>
            <Select aria-label="User" className="w-56" value={grantUser} onChange={(e) => setGrantUser(e.target.value)}>
              <option value="">Select professional…</option>
              {users.data?.filter((u) => u.role === "professional").map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
            </Select>
            <Button onClick={grant} disabled={!grantPatient || !grantUser}>Grant access</Button>
          </div>
          {grantPatient && (
            <div className="text-sm">
              <p className="mb-2 text-xs text-muted">Granted access</p>
              {access.data?.length ? access.data.map((u) => (
                <div key={u.id} className="flex items-center justify-between border-b border-line py-2 last:border-0">
                  <span>{u.name} <span className="text-xs text-muted">{u.email}</span></span>
                  <Button size="sm" variant="ghost" className="text-rose-700" onClick={() => revoke(u.id)}>Revoke</Button>
                </div>
              )) : <p className="text-xs text-muted">No additional users.</p>}
            </div>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Audit log" description="Most recent 100 entries" />
        <CardBody className="max-h-96 overflow-auto p-0">
          {logs.error ? <div className="p-5"><ErrorState message={logs.error} /></div> : !logs.data ? <div className="p-5"><SkeletonList rows={3} /></div> : (
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-white text-left text-muted"><tr className="border-b border-line"><th className="px-5 py-2">Time</th><th className="px-5 py-2">User</th><th className="px-5 py-2">Action</th><th className="px-5 py-2">Resource</th></tr></thead>
              <tbody>
                {logs.data.map((l) => (
                  <tr key={l.id} className="border-b border-line last:border-0">
                    <td className="px-5 py-2 text-muted">{formatDateTime(l.created_at)}</td>
                    <td className="px-5 py-2">{users.data?.find((u) => u.id === l.user_id)?.name ?? l.user_id ?? "—"}</td>
                    <td className="px-5 py-2 font-mono">{l.action}</td>
                    <td className="px-5 py-2">{l.resource_type} {l.resource_id}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardBody>
      </Card>
    </>
  );
}

export default function SettingsPage() {
  const { user } = useAuth();
  return (
    <>
      <PageHeader title="Settings" />
      <div className="space-y-6">
        <Card>
          <CardHeader title="Your account" />
          <CardBody>
            <dl className="grid gap-3 text-sm sm:grid-cols-3">
              <div><dt className="text-xs text-muted">Name</dt><dd>{user?.name}</dd></div>
              <div><dt className="text-xs text-muted">Email</dt><dd>{user?.email}</dd></div>
              <div><dt className="text-xs text-muted">Role</dt><dd>{user?.role === "admin" ? "Administrator" : "Healthcare professional"}</dd></div>
            </dl>
          </CardBody>
        </Card>
        <NlpStatusCard />
        {user?.role === "admin" && <AdminPanel />}
      </div>
    </>
  );
}
