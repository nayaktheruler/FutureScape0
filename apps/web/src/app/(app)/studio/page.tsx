"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Play, ShieldCheck, Sliders } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge, Button, Card, EmptyState, Input, LoadingState, Select } from "@/components/ui/Primitives";
import { ModelGraphCanvas } from "@/components/graph/ModelGraphCanvas";

function StudioInner() {
  const searchParams = useSearchParams();
  const qc = useQueryClient();
  const initialProj = searchParams.get("project") || "";

  const { data: projData, isLoading: loadingProj } = useQuery({
    queryKey: ["projects"],
    queryFn: () => apiFetch("/v1/projects"),
  });

  const projects = projData?.projects || [];
  const [projectId, setProjectId] = useState(initialProj);

  useEffect(() => {
    if (!projectId && projects.length > 0) setProjectId(projects[0].id);
  }, [projects, projectId]);

  const { data: modelsData } = useQuery({
    queryKey: ["models", projectId],
    queryFn: () => apiFetch(`/v1/models?project_id=${projectId}`),
    enabled: !!projectId,
  });
  const { data: scenData } = useQuery({
    queryKey: ["scenarios", projectId],
    queryFn: () => apiFetch(`/v1/scenarios?project_id=${projectId}`),
    enabled: !!projectId,
  });
  const { data: runsData } = useQuery({
    queryKey: ["runs", projectId],
    queryFn: () => apiFetch(`/v1/runs?project_id=${projectId}`),
    enabled: !!projectId,
  });

  const model = modelsData?.models?.[0];
  const scenarios = scenData?.scenarios || [];
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [editVal, setEditVal] = useState("");
  const [editFormula, setEditFormula] = useState("");
  const [scenarioId, setScenarioId] = useState("");
  const [runType, setRunType] = useState("deterministic");
  const [iterations, setIterations] = useState(1000);
  const [seed, setSeed] = useState(42);
  const [consoleMsg, setConsoleMsg] = useState<string | null>(null);
  const [consoleErr, setConsoleErr] = useState<string | null>(null);

  useEffect(() => {
    if (!scenarioId && scenarios.length > 0) setScenarioId(scenarios[0].id);
  }, [scenarios, scenarioId]);

  const selectedVar = model?.variables?.find((v: any) => v.variable_key === selectedKey) || model?.variables?.[0];

  useEffect(() => {
    if (selectedVar) {
      setEditVal(selectedVar.default_value !== null && selectedVar.default_value !== undefined ? String(selectedVar.default_value) : "");
      setEditFormula(selectedVar.formula || "");
    }
  }, [selectedVar?.variable_key, selectedVar?.default_value, selectedVar?.formula]);

  const saveVarMut = useMutation({
    mutationFn: () =>
      apiFetch(`/v1/models/${model.id}/variables/${selectedVar.variable_key}`, {
        method: "PATCH",
        body: JSON.stringify({
          default_value: editVal !== "" ? Number(editVal) : undefined,
          formula: editFormula || undefined,
        }),
      }),
    onSuccess: (res) => {
      setConsoleErr(null);
      setConsoleMsg(`Updated '${selectedVar.variable_key}' — Model valid: ${res.validation.valid ? "YES" : "NO"}`);
      qc.invalidateQueries({ queryKey: ["models", projectId] });
    },
    onError: (e: any) => setConsoleErr(e.message),
  });

  const approveMut = useMutation({
    mutationFn: () => apiFetch(`/v1/models/${model.id}/approve-assumptions`, { method: "POST" }),
    onSuccess: () => {
      setConsoleErr(null);
      setConsoleMsg("Assumptions approved and published as immutable model version.");
      qc.invalidateQueries({ queryKey: ["models", projectId] });
    },
    onError: (e: any) => setConsoleErr(e.message),
  });

  const runMut = useMutation({
    mutationFn: () =>
      apiFetch(`/v1/scenarios/${scenarioId}/runs`, {
        method: "POST",
        idempotencyKey: `ui-${scenarioId}-${runType}-${seed}-${Date.now()}`,
        body: JSON.stringify({
          run_type: runType,
          iterations: runType === "monte_carlo" ? Number(iterations) : 1,
          random_seed: Number(seed),
          horizon_months: model?.active_version?.horizon_months || 12,
        }),
      }),
    onSuccess: (res) => {
      setConsoleErr(null);
      setConsoleMsg(`Run ${res.id.slice(0, 8)} finished with status ${res.status} (${res.dispatch_mode}, ${res.estimated_compute_units} compute units).`);
      qc.invalidateQueries({ queryKey: ["runs", projectId] });
      qc.invalidateQueries({ queryKey: ["comparison", projectId] });
    },
    onError: (e: any) => setConsoleErr(e.message),
  });

  if (loadingProj) return <LoadingState label="Loading Scenario Control Room..." />;
  if (projects.length === 0) {
    return <EmptyState title="No projects yet" description="Create a decision project first to open the Scenario Control Room." />;
  }

  return (
    <div className="space-y-4">
      {/* Top Control Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#233047] bg-[#111827] px-4 py-3">
        <div className="flex items-center gap-3 flex-wrap">
          <span className="text-sm font-semibold">Scenario Control Room</span>
          <Select value={projectId} onChange={(e) => setProjectId(e.target.value)} className="w-64">
            {projects.map((p: any) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </Select>
          {model?.active_version && (
            <>
              <Badge tone="neutral">v{model.active_version.version_number} ({model.active_version.status})</Badge>
              <Badge tone={model.active_version.assumptions_approved ? "success" : "warning"}>
                {model.active_version.assumptions_approved ? "Assumptions Approved" : "Review Required"}
              </Badge>
            </>
          )}
        </div>
        <div className="flex items-center gap-2">
          {model && !model.active_version?.assumptions_approved && (
            <Button variant="secondary" size="sm" onClick={() => approveMut.mutate()} disabled={approveMut.isPending}>
              <ShieldCheck className="h-3.5 w-3.5" /> Approve Assumptions
            </Button>
          )}
          <Button size="sm" onClick={() => runMut.mutate()} disabled={runMut.isPending || !scenarioId}>
            <Play className="h-3.5 w-3.5" /> {runMut.isPending ? "Running..." : "Run Simulation"}
          </Button>
        </div>
      </div>

      {/* Main 3-Pane Control Room */}
      <div className="grid lg:grid-cols-12 gap-4">
        {/* Left Rail: Variables */}
        <Card className="lg:col-span-3 p-3 max-h-[520px] overflow-y-auto space-y-2">
          <div className="text-[11px] font-mono uppercase tracking-wider text-[#64748b] px-1">Model Variables ({model?.variables?.length || 0})</div>
          {(model?.variables || []).map((v: any) => (
            <button
              key={v.variable_key}
              onClick={() => setSelectedKey(v.variable_key)}
              className={`w-full text-left rounded-lg border px-2.5 py-2 text-xs transition-colors cursor-pointer ${
                selectedVar?.variable_key === v.variable_key
                  ? "border-blue-500/60 bg-blue-500/15"
                  : "border-[#233047] bg-[#0f1522] hover:border-[#334563]"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium truncate">{v.name}</span>
                <span className="font-mono text-[10px] text-[#64748b]">{v.kind}</span>
              </div>
              <div className="flex items-center justify-between text-[11px] font-mono text-[#94a3b8] mt-0.5">
                <span>{v.default_value !== null && v.default_value !== undefined ? v.default_value : "formula"}</span>
                <span>{v.unit}</span>
              </div>
            </button>
          ))}
        </Card>

        {/* Center Canvas: Dependency Graph */}
        <div className="lg:col-span-6">
          <ModelGraphCanvas
            variables={model?.variables || []}
            edges={model?.edges || []}
            selectedKey={selectedVar?.variable_key}
            onSelectVariable={(k) => setSelectedKey(k)}
          />
        </div>

        {/* Right Inspector */}
        <Card className="lg:col-span-3 p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Sliders className="h-4 w-4 text-blue-400" /> Variable Inspector
          </div>
          {selectedVar ? (
            <div className="space-y-3 text-xs">
              <div>
                <div className="font-mono text-[11px] text-blue-300">{selectedVar.variable_key}</div>
                <div className="font-semibold text-sm">{selectedVar.name}</div>
                <p className="text-[#94a3b8] mt-0.5">{selectedVar.description}</p>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded bg-[#0f1522] border border-[#233047] p-2">
                  <div className="text-[#64748b] text-[10px]">SOURCE</div>
                  <div className="font-mono">{selectedVar.source}</div>
                </div>
                <div className="rounded bg-[#0f1522] border border-[#233047] p-2">
                  <div className="text-[#64748b] text-[10px]">CONFIDENCE</div>
                  <div className={`font-mono ${selectedVar.confidence === "low" ? "text-amber-400" : "text-emerald-400"}`}>
                    {selectedVar.confidence}
                  </div>
                </div>
              </div>
              {selectedVar.default_value !== null && selectedVar.default_value !== undefined && (
                <div>
                  <label className="block text-[#94a3b8] mb-1">Default Value ({selectedVar.unit})</label>
                  <Input type="number" step="any" value={editVal} onChange={(e) => setEditVal(e.target.value)} />
                  <div className="text-[10px] text-[#64748b] mt-1 font-mono">
                    Range: [{selectedVar.min_value ?? "-∞"}, {selectedVar.max_value ?? "+∞"}]
                  </div>
                </div>
              )}
              {selectedVar.formula !== null && selectedVar.formula !== undefined && (
                <div>
                  <label className="block text-[#94a3b8] mb-1">Formula (Safe AST)</label>
                  <textarea
                    rows={3}
                    value={editFormula}
                    onChange={(e) => setEditFormula(e.target.value)}
                    className="w-full rounded-lg border border-[#334563] bg-[#0f1522] p-2 font-mono text-[11px] text-amber-200"
                  />
                </div>
              )}
              <Button size="sm" variant="secondary" className="w-full" onClick={() => saveVarMut.mutate()} disabled={saveVarMut.isPending}>
                <CheckCircle2 className="h-3.5 w-3.5" /> Save & Validate Variable
              </Button>
            </div>
          ) : (
            <div className="text-xs text-[#64748b]">Click a node in the dependency graph to inspect it.</div>
          )}
        </Card>
      </div>

      {/* Bottom Run Console */}
      <Card className="p-4 space-y-3">
        <div className="grid sm:grid-cols-5 gap-3 items-end">
          <div>
            <label className="block text-[11px] text-[#64748b] mb-1">Scenario</label>
            <Select value={scenarioId} onChange={(e) => setScenarioId(e.target.value)}>
              {scenarios.map((s: any) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </Select>
          </div>
          <div>
            <label className="block text-[11px] text-[#64748b] mb-1">Simulation Method</label>
            <Select value={runType} onChange={(e) => setRunType(e.target.value)}>
              <option value="deterministic">Deterministic (12 mo)</option>
              <option value="monte_carlo">Monte Carlo (Seeded)</option>
              <option value="sensitivity">Sensitivity Tornado</option>
              <option value="sweep">Price Parameter Sweep</option>
            </Select>
          </div>
          <div>
            <label className="block text-[11px] text-[#64748b] mb-1">Iterations</label>
            <Input type="number" min={100} max={25000} disabled={runType !== "monte_carlo"} value={iterations} onChange={(e) => setIterations(Number(e.target.value))} />
          </div>
          <div>
            <label className="block text-[11px] text-[#64748b] mb-1">Random Seed</label>
            <Input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} />
          </div>
          <div className="text-[11px] font-mono text-[#94a3b8] pb-2">
            Est. compute: {runType === "monte_carlo" ? Math.max(1, iterations / 250).toFixed(1) : "1.0"} units
          </div>
        </div>
        {consoleMsg && <div className="rounded-lg bg-emerald-950/30 border border-emerald-500/30 px-3 py-2 text-xs font-mono text-emerald-200">{consoleMsg}</div>}
        {consoleErr && <div className="rounded-lg bg-red-950/30 border border-red-500/30 px-3 py-2 text-xs font-mono text-red-200">{consoleErr}</div>}

        <div className="text-[11px] font-mono text-[#64748b]">
          Latest runs: {(runsData?.runs || []).slice(0, 4).map((r: any) => `${r.run_type}:${r.status}(${r.id.slice(0, 6)})`).join("  •  ") || "none"}
        </div>
      </Card>
    </div>
  );
}

export default function StudioPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading Studio..." />}>
      <StudioInner />
    </Suspense>
  );
}
