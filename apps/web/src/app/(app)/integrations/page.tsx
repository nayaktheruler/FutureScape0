"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Plug, Webhook } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge, Button, Card, Input, LoadingState, PermissionDeniedState } from "@/components/ui/Primitives";

export default function IntegrationsPage() {
  const qc = useQueryClient();
  const { data: keysData, isLoading: l1, error } = useQuery({ queryKey: ["api-keys"], queryFn: () => apiFetch("/v1/api-keys") });
  const { data: hooksData } = useQuery({ queryKey: ["webhooks"], queryFn: () => apiFetch("/v1/webhooks"), enabled: !error });
  const [keyName, setKeyName] = useState("");
  const [newKeySecret, setNewKeySecret] = useState<string | null>(null);
  const [hookName, setHookName] = useState("");
  const [hookUrl, setHookUrl] = useState("");
  const [hookErr, setHookErr] = useState<string | null>(null);

  const keyMut = useMutation({
    mutationFn: () => apiFetch("/v1/api-keys", { method: "POST", body: JSON.stringify({ name: keyName }) }),
    onSuccess: (r) => {
      setKeyName("");
      setNewKeySecret(r.secret_once);
      qc.invalidateQueries({ queryKey: ["api-keys"] });
    },
  });

  const revokeMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/api-keys/${id}/revoke`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["api-keys"] }),
  });

  const hookMut = useMutation({
    mutationFn: () => apiFetch("/v1/webhooks", { method: "POST", body: JSON.stringify({ name: hookName, url: hookUrl }) }),
    onSuccess: () => {
      setHookName("");
      setHookUrl("");
      setHookErr(null);
      qc.invalidateQueries({ queryKey: ["webhooks"] });
    },
    onError: (e: any) => setHookErr(e.message),
  });

  if (l1) return <LoadingState label="Loading integrations..." />;
  if (error) return <PermissionDeniedState message="Integration, API key, and webhook management requires Admin or Owner role." />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Integrations, API Keys & Webhooks</h1>
        <p className="text-sm text-[#94a3b8]">Scoped API keys are stored as SHA-256 hashes only. Webhooks enforce HTTPS and SSRF private-IP blocking.</p>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <Card className="p-5 space-y-4">
          <h2 className="text-sm font-semibold flex items-center gap-2"><KeyRound className="h-4 w-4 text-blue-400" /> Scoped API Keys</h2>
          <form onSubmit={(e) => { e.preventDefault(); keyMut.mutate(); }} className="flex gap-2">
            <Input required value={keyName} onChange={(e) => setKeyName(e.target.value)} placeholder="Key name (e.g., BI Pipeline)" />
            <Button type="submit" size="sm">Generate</Button>
          </form>
          {newKeySecret && (
            <div className="rounded-lg bg-emerald-950/30 border border-emerald-500/30 p-3 text-xs font-mono text-emerald-200 break-all">
              Shown once — copy now: <strong>{newKeySecret}</strong>
            </div>
          )}
          <div className="space-y-2">
            {(keysData?.api_keys || []).map((k: any) => (
              <div key={k.id} className="flex items-center justify-between rounded-lg bg-[#0f1522] border border-[#233047] px-3 py-2 text-xs">
                <div>
                  <div className="font-medium">{k.name}</div>
                  <div className="font-mono text-[#64748b]">{k.key_prefix}••••••••</div>
                </div>
                {k.is_revoked ? (
                  <Badge tone="danger">Revoked</Badge>
                ) : (
                  <Button variant="danger" size="sm" onClick={() => revokeMut.mutate(k.id)}>Revoke</Button>
                )}
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5 space-y-4">
          <h2 className="text-sm font-semibold flex items-center gap-2"><Webhook className="h-4 w-4 text-blue-400" /> Webhook Endpoints (SSRF-Protected)</h2>
          <form onSubmit={(e) => { e.preventDefault(); hookMut.mutate(); }} className="space-y-2">
            <Input required value={hookName} onChange={(e) => setHookName(e.target.value)} placeholder="Endpoint name" />
            <Input required value={hookUrl} onChange={(e) => setHookUrl(e.target.value)} placeholder="https://example.com/webhooks/futurescape" />
            <Button type="submit" size="sm">Register Webhook</Button>
            {hookErr && <div className="text-xs text-red-300 font-mono">{hookErr}</div>}
          </form>
          <div className="space-y-2">
            {(hooksData?.webhooks || []).map((w: any) => (
              <div key={w.id} className="rounded-lg bg-[#0f1522] border border-[#233047] px-3 py-2 text-xs">
                <div className="font-medium">{w.name}</div>
                <div className="font-mono text-[#64748b] truncate">{w.url}</div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold flex items-center gap-2"><Plug className="h-4 w-4 text-blue-400" /> Planned Enterprise Connectors (Phase 4 Roadmap)</h2>
        <div className="grid sm:grid-cols-3 lg:grid-cols-5 gap-3 text-xs">
          {["Google Sheets", "QuickBooks / Xero", "Stripe Revenue", "HubSpot CRM", "PostgreSQL / Warehouse"].map((c) => (
            <div key={c} className="rounded-lg bg-[#0f1522] border border-[#233047] p-3">
              <div className="font-medium">{c}</div>
              <Badge tone="neutral" className="mt-2">Planned</Badge>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
