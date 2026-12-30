"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitBranch, Play, Plus, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatCurrency } from "@/lib/format";
import { Badge, Button, Card, EmptyState, Input, LoadingState, Select } from "@/components/ui/Primitives";

export default function ScenariosPage() {
  const qc = useQueryClient();
  const { data: projData } = useQuery({ queryKey: ["projects"], queryFn: () => apiFetch("/v1/projects") });
  const projects = projData?.projects || [];
  const { data, isLoading } = useQuery({ queryKey: ["scenarios-all"], queryFn: () => apiFetch("/v1/scenarios") });

  const [projectId, setProjectId] = useState("");
  const [name, setName] = useState("");
  const [type, setType] = useState("custom");
  const [price, setPrice] = useState("138");
  const [mktg, setMktg] = useState("10000");
  const [elasticity, setElasticity] = useState("-1.15");
  const [msg, setMsg] = useState<string | null>(null);

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch(`/v1/projects/${projectId || projects[0]?.id}/scenarios`, {
        method: "POST",
        body: JSON.stringify({
          name,
          scenario_type: type,
          parameter_overrides: {
            price: Number(price),
            marketing_spend_monthly: Number(mktg),
            price_elasticity: Number(elasticity),
          },
        }),
      }),
    onSuccess: () => {
      setName("");
      setMsg("Scenario created. Click Run to compute deterministic projections.");
      qc.invalidateQueries({ queryKey: ["scenarios-all"] });
    },
    onError: (e: any) => setMsg(e.message),
  });

  const runMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/v1/scenarios/${id}/runs`, {
        method: "POST",
        body: JSON.stringify({ run_type: "deterministic", horizon_months: 12 }),
      }),
    onSuccess: (r) => {
      setMsg(`Run ${r.id.slice(0, 8)} completed (${r.status}).`);
      qc.invalidateQueries({ queryKey: ["scenarios-all"] });
    },
  });

  const delMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/scenarios/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["scenarios-all"] }),
  });

  if (isLoading) return <LoadingState label="Loading scenarios..." />;
  const scenarios = data?.scenarios || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Scenario Library</h1>
        <p className="text-sm text-[#94a3b8]">Design baseline, optimistic, downside, stress-test, and custom parameter variants.</p>
      </div>

      {projects.length > 0 && (
        <Card className="p-5 space-y-3">
          <div className="text-sm font-semibold flex items-center gap-2"><Plus className="h-4 w-4 text-blue-400" /> Create New Scenario</div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMut.mutate();
            }}
            className="grid sm:grid-cols-6 gap-2.5 items-end"
          >
            <div className="sm:col-span-2">
              <label className="text-[11px] text-[#64748b]">Project</label>
              <Select value={projectId || projects[0]?.id} onChange={(e) => setProjectId(e.target.value)}>
                {projects.map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </Select>
            </div>
            <div>
              <label className="text-[11px] text-[#64748b]">Name</label>
              <Input required value={name} onChange={(e) => setName(e.target.value)} placeholder="+10% Price + Boost" />
            </div>
            <div>
              <label className="text-[11px] text-[#64748b]">Type</label>
              <Select value={type} onChange={(e) => setType(e.target.value)}>
                <option value="optimistic">Optimistic</option>
                <option value="downside">Downside</option>
                <option value="stress_test">Stress Test</option>
                <option value="custom">Custom</option>
              </Select>
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              <div>
                <label className="text-[11px] text-[#64748b]">Price</label>
                <Input type="number" step="any" value={price} onChange={(e) => setPrice(e.target.value)} />
              </div>
              <div>
                <label className="text-[11px] text-[#64748b]">Elast.</label>
                <Input type="number" step="0.05" value={elasticity} onChange={(e) => setElasticity(e.target.value)} />
              </div>
            </div>
            <Button type="submit" size="md" disabled={createMut.isPending}>Add</Button>
          </form>
          {msg && <div className="text-xs font-mono text-emerald-300">{msg}</div>}
        </Card>
      )}

      {scenarios.length === 0 ? (
        <EmptyState icon={<GitBranch className="h-6 w-6" />} title="No scenarios created" description="Create a decision project first, then add alternative scenarios to compare." />
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {scenarios.map((s: any) => (
            <Card key={s.id} className="p-5 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold">{s.name}</h2>
                  <p className="text-xs text-[#94a3b8] mt-0.5">{s.description}</p>
                </div>
                <Badge tone={s.is_baseline ? "neutral" : s.scenario_type === "stress_test" ? "danger" : "accent"}>
                  {s.scenario_type.replace("_", " ")}
                </Badge>
              </div>
              <div className="flex flex-wrap gap-1.5 text-[11px] font-mono">
                {Object.entries(s.parameter_overrides || {}).length === 0 ? (
                  <span className="text-[#64748b]">Uses approved model defaults</span>
                ) : (
                  Object.entries(s.parameter_overrides).map(([k, v]: any) => (
                    <span key={k} className="rounded bg-[#0f1522] border border-[#233047] px-2 py-0.5 text-blue-300">
                      {k}: {v}
                    </span>
                  ))
                )}
              </div>
              <div className="flex items-center justify-between pt-3 border-t border-[#233047] text-xs">
                <div className="font-mono text-[#94a3b8]">
                  {s.latest_run ? `Profit: ${formatCurrency(s.latest_run.metrics_summary?.total_net_profit)}` : "Not yet run"}
                </div>
                <div className="flex gap-2">
                  {!s.is_baseline && (
                    <Button variant="ghost" size="sm" onClick={() => delMut.mutate(s.id)}>
                      <Trash2 className="h-3.5 w-3.5 text-red-400" />
                    </Button>
                  )}
                  <Button variant="secondary" size="sm" onClick={() => runMut.mutate(s.id)} disabled={runMut.isPending}>
                    <Play className="h-3.5 w-3.5" /> Run
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
