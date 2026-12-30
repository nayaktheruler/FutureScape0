"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, ShieldCheck } from "lucide-react";
import { apiFetch, downloadExport } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { Badge, Button, Card, LoadingState, PermissionDeniedState } from "@/components/ui/Primitives";

export default function AuditPage() {
  const { data, isLoading, error } = useQuery({ queryKey: ["audit"], queryFn: () => apiFetch("/v1/audit-events") });
  const { data: copilotLogs } = useQuery({ queryKey: ["copilot-logs"], queryFn: () => apiFetch("/v1/copilot/logs"), enabled: !error });

  if (isLoading) return <LoadingState label="Loading audit trail..." />;
  if (error) return <PermissionDeniedState message="Immutable audit logs require Owner, Admin, or Auditor role." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Audit & Governance</h1>
          <p className="text-sm text-[#94a3b8]">Append-only record of sensitive actions, RBAC updates, exports, approvals, and AI tool provenance.</p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => downloadExport("/v1/audit-events/export", "futurescape-audit-events.csv")}>
          <Download className="h-3.5 w-3.5" /> Export CSV (Formula-Safe)
        </Button>
      </div>

      <Card className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="border-b border-[#233047] text-[#64748b]">
            <tr className="text-left">
              <th className="p-3">Timestamp</th>
              <th className="p-3">Actor</th>
              <th className="p-3">Action</th>
              <th className="p-3">Entity</th>
              <th className="p-3">Correlation ID</th>
            </tr>
          </thead>
          <tbody>
            {(data?.events || []).map((e: any) => (
              <tr key={e.id} className="border-b border-[#233047]/60">
                <td className="p-3 text-[#64748b] whitespace-nowrap">{formatDate(e.created_at)}</td>
                <td className="p-3 font-mono text-[#cbd5e1]">{e.actor_email}</td>
                <td className="p-3 font-mono text-blue-300">{e.action}</td>
                <td className="p-3 text-[#94a3b8]">{e.entity_type} {e.entity_id ? `(${e.entity_id.slice(0, 8)})` : ""}</td>
                <td className="p-3 font-mono text-[#64748b]">{e.correlation_id?.slice(0, 12) || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {(copilotLogs?.logs || []).length > 0 && (
        <Card className="p-5 space-y-3">
          <h2 className="text-sm font-semibold flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-emerald-400" /> AI Copilot Provenance Log</h2>
          <div className="space-y-2 text-xs">
            {copilotLogs.logs.map((l: any) => (
              <div key={l.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[#0f1522] border border-[#233047] px-3 py-2 font-mono">
                <span>{l.provider} / {l.model_name} ({l.prompt_template_version})</span>
                <div className="flex gap-2">
                  {l.redacted_pii_count > 0 && <Badge tone="warning">Redacted {l.redacted_pii_count} PII</Badge>}
                  <Badge tone={l.injection_detected ? "danger" : "success"}>{l.status}</Badge>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
