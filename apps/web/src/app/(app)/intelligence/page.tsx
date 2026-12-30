"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Compass, Plus, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatCurrency } from "@/lib/format";
import { Badge, Button, Card, Input, LoadingState, Select } from "@/components/ui/Primitives";

export default function IntelligencePage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"market" | "competitors" | "decisions" | "actions">("market");

  const { data: mkts, isLoading: l1 } = useQuery({ queryKey: ["markets"], queryFn: () => apiFetch("/v1/startup/markets") });
  const { data: comps } = useQuery({ queryKey: ["competitors"], queryFn: () => apiFetch("/v1/startup/competitors") });
  const { data: decs } = useQuery({ queryKey: ["decisions"], queryFn: () => apiFetch("/v1/startup/decisions") });
  const { data: acts } = useQuery({ queryKey: ["actions"], queryFn: () => apiFetch("/v1/startup/actions") });

  const [seg, setSeg] = useState("");
  const [accts, setAccts] = useState("25000");
  const [arpu, setArpu] = useState("1200");
  const [compName, setCompName] = useState("");
  const [compUrl, setCompUrl] = useState("");
  const [compPrice, setCompPrice] = useState("");
  const [decTitle, setDecTitle] = useState("");
  const [decExp, setDecExp] = useState("150000");
  const [decAct, setDecAct] = useState("132000");
  const [actTitle, setActTitle] = useState("");
  const [actPrio, setActPrio] = useState("high");
  const [err, setErr] = useState<string | null>(null);

  const addMkt = useMutation({
    mutationFn: () => apiFetch("/v1/startup/markets", { method: "POST", body: JSON.stringify({ segment_name: seg, total_accounts: Number(accts), serviceable_pct: 25, obtainable_share_pct: 6, annual_arpu: Number(arpu) }) }),
    onSuccess: () => { setSeg(""); qc.invalidateQueries({ queryKey: ["markets"] }); },
  });
  const addComp = useMutation({
    mutationFn: () => apiFetch("/v1/startup/competitors", { method: "POST", body: JSON.stringify({ name: compName, source_url: compUrl, pricing_summary: compPrice }) }),
    onSuccess: () => { setCompName(""); setCompUrl(""); setCompPrice(""); qc.invalidateQueries({ queryKey: ["competitors"] }); },
  });
  const delComp = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/startup/competitors/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["competitors"] }),
  });
  const addDec = useMutation({
    mutationFn: () => apiFetch("/v1/startup/decisions", { method: "POST", body: JSON.stringify({ title: decTitle, expected_profit: Number(decExp), actual_profit: Number(decAct) }) }),
    onSuccess: () => { setDecTitle(""); qc.invalidateQueries({ queryKey: ["decisions"] }); },
  });
  const addAct = useMutation({
    mutationFn: () => apiFetch("/v1/startup/actions", { method: "POST", body: JSON.stringify({ title: actTitle, priority: actPrio }) }),
    onSuccess: () => { setActTitle(""); qc.invalidateQueries({ queryKey: ["actions"] }); },
  });
  const approveAct = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/startup/actions/${id}`, { method: "PATCH", body: JSON.stringify({ approval_status: "approved", completion_status: "in_progress" }) }),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ["actions"] }); },
    onError: (e: any) => setErr(e.message),
  });

  if (l1) return <LoadingState label="Loading Decision Intelligence Hub..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Compass className="h-6 w-6 text-purple-400" /> Market, Competitors, Regret &amp; Action Planner
          </h1>
          <p className="text-sm text-[#a5b4fc]/85">TAM/SAM/SOM estimation, source-cited competitors, decision memory, and approved execution tasks.</p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "market", label: "TAM / SAM / SOM" },
            { id: "competitors", label: "Competitors" },
            { id: "decisions", label: "Decision Memory" },
            { id: "actions", label: "Action Planner" },
          ].map((t) => (
            <Button key={t.id} size="sm" variant={tab === t.id ? "primary" : "secondary"} onClick={() => setTab(t.id as any)}>
              {t.label}
            </Button>
          ))}
        </div>
      </div>

      {err && <div className="rounded-xl bg-rose-950/30 border border-rose-500/35 px-4 py-2 text-xs text-rose-200">{err}</div>}

      {tab === "market" && (
        <Card className="p-5 space-y-4">
          <form onSubmit={(e) => { e.preventDefault(); if (seg.trim()) addMkt.mutate(); }} className="grid sm:grid-cols-4 gap-2.5">
            <Input required value={seg} onChange={(e) => setSeg(e.target.value)} placeholder="Segment name" />
            <Input type="number" value={accts} onChange={(e) => setAccts(e.target.value)} placeholder="Total accounts" />
            <Input type="number" value={arpu} onChange={(e) => setArpu(e.target.value)} placeholder="Annual ARPU ($)" />
            <Button type="submit"><Plus className="h-3.5 w-3.5" /> Estimate Segment</Button>
          </form>
          <div className="grid md:grid-cols-2 gap-3">
            {(mkts?.markets || []).map((m: any) => (
              <div key={m.id} className="rounded-xl bg-[#0b091c]/85 border border-[#8b5cf6]/25 p-4 space-y-2 text-xs">
                <div className="flex justify-between items-center">
                  <span className="font-semibold text-sm text-white">{m.segment_name}</span>
                  <Badge tone="warning">{m.estimate_type}</Badge>
                </div>
                <div className="grid grid-cols-3 gap-2 font-mono">
                  <div><span className="text-[#7c7aa8] block text-[10px]">TAM</span><span className="text-pink-300 font-bold">{formatCurrency(m.tam_value, "USD", true)}</span></div>
                  <div><span className="text-[#7c7aa8] block text-[10px]">SAM</span><span className="text-purple-300 font-bold">{formatCurrency(m.sam_value, "USD", true)}</span></div>
                  <div><span className="text-[#7c7aa8] block text-[10px]">SOM</span><span className="text-cyan-300 font-bold">{formatCurrency(m.som_value, "USD", true)}</span></div>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {tab === "competitors" && (
        <Card className="p-5 space-y-4">
          <form onSubmit={(e) => { e.preventDefault(); if (compName.trim() && compUrl.trim()) addComp.mutate(); }} className="grid sm:grid-cols-4 gap-2.5">
            <Input required value={compName} onChange={(e) => setCompName(e.target.value)} placeholder="Competitor name" />
            <Input required value={compUrl} onChange={(e) => setCompUrl(e.target.value)} placeholder="Source URL (required)" />
            <Input value={compPrice} onChange={(e) => setCompPrice(e.target.value)} placeholder="Observed pricing" />
            <Button type="submit"><Plus className="h-3.5 w-3.5" /> Track Source</Button>
          </form>
          <div className="space-y-2">
            {(comps?.competitors || []).map((c: any) => (
              <div key={c.id} className="flex items-center justify-between gap-3 rounded-xl bg-[#0b091c]/85 border border-[#8b5cf6]/25 p-3 text-xs">
                <div>
                  <div className="font-semibold text-white">{c.name} <span className="font-mono text-cyan-300 ml-2">{c.pricing_summary}</span></div>
                  <div className="text-[#7c7aa8] font-mono truncate max-w-lg">Source: {c.source_url} • {c.collected_date}</div>
                </div>
                <Button variant="ghost" size="sm" onClick={() => delComp.mutate(c.id)}><Trash2 className="h-3.5 w-3.5 text-rose-400" /></Button>
              </div>
            ))}
          </div>
        </Card>
      )}

      {tab === "decisions" && (
        <Card className="p-5 space-y-4">
          <form onSubmit={(e) => { e.preventDefault(); if (decTitle.trim()) addDec.mutate(); }} className="grid sm:grid-cols-4 gap-2.5">
            <Input required value={decTitle} onChange={(e) => setDecTitle(e.target.value)} placeholder="Decision title" />
            <Input type="number" value={decExp} onChange={(e) => setDecExp(e.target.value)} placeholder="Expected profit ($)" />
            <Input type="number" value={decAct} onChange={(e) => setDecAct(e.target.value)} placeholder="Actual profit ($)" />
            <Button type="submit"><Plus className="h-3.5 w-3.5" /> Log Decision</Button>
          </form>
          <div className="space-y-2">
            {(decs?.decisions || []).map((d: any) => (
              <div key={d.id} className="rounded-xl bg-[#0b091c]/85 border border-[#8b5cf6]/25 p-3.5 text-xs flex flex-wrap justify-between gap-2">
                <div>
                  <div className="font-semibold text-white">{d.title}</div>
                  <div className="font-mono text-[#a5b4fc]">Expected: {formatCurrency(d.expected_profit)} • Actual: {formatCurrency(d.actual_profit)}</div>
                </div>
                {d.forecast_error_profit !== null && (
                  <Badge tone={d.forecast_error_profit >= 0 ? "success" : "danger"}>
                    Forecast Error: {d.forecast_error_profit >= 0 ? "+" : ""}{formatCurrency(d.forecast_error_profit)}
                  </Badge>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}

      {tab === "actions" && (
        <Card className="p-5 space-y-4">
          <form onSubmit={(e) => { e.preventDefault(); if (actTitle.trim()) addAct.mutate(); }} className="grid sm:grid-cols-4 gap-2.5">
            <Input className="sm:col-span-2" required value={actTitle} onChange={(e) => setActTitle(e.target.value)} placeholder="Action task from approved simulation..." />
            <Select value={actPrio} onChange={(e) => setActPrio(e.target.value)}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </Select>
            <Button type="submit"><Plus className="h-3.5 w-3.5" /> Draft Action</Button>
          </form>
          <div className="space-y-2">
            {(acts?.actions || []).map((a: any) => (
              <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-[#0b091c]/85 border border-[#8b5cf6]/25 p-3 text-xs">
                <div className="flex items-center gap-2">
                  <Badge tone={a.priority === "critical" || a.priority === "high" ? "danger" : "neutral"}>{a.priority}</Badge>
                  <span className="font-medium text-white">{a.title}</span>
                </div>
                <div className="flex items-center gap-2">
                  <Badge tone={a.approval_status === "approved" ? "success" : "warning"}>{a.approval_status.replace("_", " ")}</Badge>
                  {a.approval_status !== "approved" && (
                    <Button size="sm" variant="secondary" onClick={() => approveAct.mutate(a.id)}>
                      <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
