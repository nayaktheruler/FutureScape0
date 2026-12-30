"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatDate, ROLE_LABELS } from "@/lib/format";
import { Badge, Button, Card, Input, LoadingState, PermissionDeniedState, Select } from "@/components/ui/Primitives";

export default function TeamPage() {
  const qc = useQueryClient();
  const { data: membersData, isLoading, error } = useQuery({ queryKey: ["members"], queryFn: () => apiFetch("/v1/organizations/current/members") });
  const { data: invData } = useQuery({ queryKey: ["invitations"], queryFn: () => apiFetch("/v1/organizations/current/invitations"), enabled: !error });
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("analyst");
  const [issuedToken, setIssuedToken] = useState<string | null>(null);
  const [formErr, setFormErr] = useState<string | null>(null);

  const invMut = useMutation({
    mutationFn: () => apiFetch("/v1/organizations/current/invitations", { method: "POST", body: JSON.stringify({ email, role }) }),
    onSuccess: (r) => {
      setEmail("");
      setFormErr(null);
      setIssuedToken(r.invite_token);
      qc.invalidateQueries({ queryKey: ["invitations"] });
    },
    onError: (e: any) => setFormErr(e.message),
  });

  const roleMut = useMutation({
    mutationFn: ({ id, nextRole }: { id: string; nextRole: string }) =>
      apiFetch(`/v1/organizations/current/members/${id}`, { method: "PATCH", body: JSON.stringify({ role: nextRole }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["members"] }),
    onError: (e: any) => setFormErr(e.message),
  });

  if (isLoading) return <LoadingState label="Loading team & access..." />;
  if (error) return <PermissionDeniedState message="Your role cannot view organization membership." />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Team & Access (RBAC)</h1>
        <p className="text-sm text-[#94a3b8]">Enforce least privilege across Owner, Admin, Model Builder, Analyst, Viewer, and Auditor roles.</p>
      </div>

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold flex items-center gap-2"><UserPlus className="h-4 w-4 text-blue-400" /> Invite Team Member</h2>
        <form onSubmit={(e) => { e.preventDefault(); invMut.mutate(); }} className="grid sm:grid-cols-4 gap-2.5">
          <Input className="sm:col-span-2" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="colleague@company.com" />
          <Select value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="admin">Admin</option>
            <option value="model_builder">Model Builder</option>
            <option value="analyst">Analyst</option>
            <option value="viewer">Viewer</option>
            <option value="auditor">Auditor</option>
          </Select>
          <Button type="submit" disabled={invMut.isPending}>Send Invite</Button>
        </form>
        {issuedToken && (
          <div className="rounded-lg bg-emerald-950/30 border border-emerald-500/30 p-3 text-xs font-mono text-emerald-200 break-all">
            Invite token (dev preview): <strong>{issuedToken}</strong>
          </div>
        )}
        {formErr && <div className="text-xs text-red-300 font-mono">{formErr}</div>}
      </Card>

      <Card className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="border-b border-[#233047] text-[#64748b]">
            <tr className="text-left">
              <th className="p-3">Member</th>
              <th className="p-3">Email</th>
              <th className="p-3">MFA</th>
              <th className="p-3">Role</th>
              <th className="p-3">Joined</th>
            </tr>
          </thead>
          <tbody>
            {(membersData?.members || []).map((m: any) => (
              <tr key={m.id} className="border-b border-[#233047]/60">
                <td className="p-3 font-medium">{m.full_name}</td>
                <td className="p-3 font-mono text-[#94a3b8]">{m.email}</td>
                <td className="p-3">
                  <Badge tone={m.mfa_enabled ? "success" : "neutral"}>{m.mfa_enabled ? "Enabled" : "Off"}</Badge>
                </td>
                <td className="p-3">
                  <select
                    value={m.role}
                    onChange={(e) => roleMut.mutate({ id: m.id, nextRole: e.target.value })}
                    className="rounded border border-[#334563] bg-[#0f1522] px-2 py-1 text-xs"
                  >
                    {Object.entries(ROLE_LABELS).map(([k, label]) => (
                      <option key={k} value={k}>{label}</option>
                    ))}
                  </select>
                </td>
                <td className="p-3 text-[#64748b]">{formatDate(m.joined_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {(invData?.invitations || []).length > 0 && (
        <Card className="p-5 space-y-2">
          <h2 className="text-sm font-semibold">Pending & Past Invitations</h2>
          {invData.invitations.map((i: any) => (
            <div key={i.id} className="flex items-center justify-between text-xs border-b border-[#233047]/50 py-2">
              <span className="font-mono">{i.email}</span>
              <div className="flex items-center gap-2">
                <Badge tone="neutral">{ROLE_LABELS[i.role] || i.role}</Badge>
                <Badge tone={i.status === "accepted" ? "success" : "warning"}>{i.status}</Badge>
              </div>
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}
