"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, Link2, ShieldOff } from "lucide-react";
import { apiFetch, downloadExport } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { Badge, Button, Card, EmptyState, LoadingState } from "@/components/ui/Primitives";

export default function ReportsPage() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["reports"], queryFn: () => apiFetch("/v1/reports") });
  const [shareNote, setShareNote] = useState<string | null>(null);

  const shareMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/artifacts/${id}/share`, { method: "POST" }),
    onSuccess: (r) => {
      setShareNote(`Share token created (expires ${formatDate(r.expires_at)}): ${r.share_token}`);
      qc.invalidateQueries({ queryKey: ["reports"] });
    },
  });

  const revokeMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/artifacts/${id}/revoke-share`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reports"] }),
  });

  if (isLoading) return <LoadingState label="Loading reports & artifacts..." />;
  const artifacts = data?.artifacts || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Reports & Artifacts</h1>
        <p className="text-sm text-[#94a3b8]">Private PDF decision briefs, formula-safe CSV exports, and revocable share tokens.</p>
      </div>

      {shareNote && (
        <div className="rounded-lg bg-emerald-950/30 border border-emerald-500/30 px-4 py-2 text-xs font-mono text-emerald-200 break-all">
          {shareNote}
        </div>
      )}

      {artifacts.length === 0 ? (
        <EmptyState icon={<FileText className="h-6 w-6" />} title="No artifacts yet" description="Run a simulation or export a PDF/CSV brief from Future Comparison." />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="border-b border-[#233047] text-[#64748b]">
              <tr className="text-left">
                <th className="p-3">Filename</th>
                <th className="p-3">Type</th>
                <th className="p-3">Share Status</th>
                <th className="p-3">Created</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {artifacts.map((a: any) => (
                <tr key={a.id} className="border-b border-[#233047]/60">
                  <td className="p-3 font-mono">{a.filename}</td>
                  <td className="p-3"><Badge tone="neutral">{a.artifact_type}</Badge></td>
                  <td className="p-3">
                    {a.has_share_link ? (
                      <Badge tone={a.share_revoked ? "danger" : "success"}>
                        {a.share_revoked ? "Revoked" : `Active until ${formatDate(a.share_expires_at)}`}
                      </Badge>
                    ) : (
                      <span className="text-[#64748b]">Private</span>
                    )}
                  </td>
                  <td className="p-3 text-[#64748b]">{formatDate(a.created_at)}</td>
                  <td className="p-3 text-right space-x-1.5 whitespace-nowrap">
                    {a.run_id && (
                      <Button variant="secondary" size="sm" onClick={() => downloadExport(`/v1/runs/${a.run_id}/export/pdf`, `brief-${a.run_id.slice(0, 8)}.pdf`)}>
                        <Download className="h-3 w-3" /> PDF
                      </Button>
                    )}
                    <Button variant="secondary" size="sm" onClick={() => shareMut.mutate(a.id)}>
                      <Link2 className="h-3 w-3" /> Share
                    </Button>
                    {a.has_share_link && !a.share_revoked && (
                      <Button variant="danger" size="sm" onClick={() => revokeMut.mutate(a.id)}>
                        <ShieldOff className="h-3 w-3" /> Revoke
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
