"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Download, FileSpreadsheet, HelpCircle } from "lucide-react";
import { apiFetch, downloadExport } from "@/lib/api";
import { formatCurrency, formatNumber, formatPct } from "@/lib/format";
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState, Select } from "@/components/ui/Primitives";
import {
  DistributionHistogram,
  PriceSweepChart,
  ScenarioSeriesChart,
  TornadoChart,
  UncertaintyBandChart,
} from "@/components/charts/SimulationCharts";

function ComparisonInner() {
  const sp = useSearchParams();
  const [projectId, setProjectId] = useState(sp.get("project") || "");
  const [selectedMetric, setSelectedMetric] = useState<"net_profit" | "revenue" | "cash" | "customers">("net_profit");

  const { data: projData, isLoading: loadingProj } = useQuery({
    queryKey: ["projects"],
    queryFn: () => apiFetch("/v1/projects"),
  });
  const projects = projData?.projects || [];

  useEffect(() => {
    if (!projectId && projects.length > 0) setProjectId(projects[0].id);
  }, [projects, projectId]);

  const { data: cmp, isLoading, error, refetch } = useQuery({
    queryKey: ["comparison", projectId],
    queryFn: () => apiFetch(`/v1/projects/${projectId}/comparison`),
    enabled: !!projectId,
  });

  const mcScenario = cmp?.scenarios?.find((s: any) => s.monte_carlo);
  const targetExplainRunId = cmp?.scenarios?.find((s: any) => !s.is_baseline && s.det_run_id)?.det_run_id;

  const { data: explainData } = useQuery({
    queryKey: ["explain", targetExplainRunId],
    queryFn: () => apiFetch(`/v1/runs/${targetExplainRunId}/explanations`, { method: "POST" }),
    enabled: !!targetExplainRunId,
  });

  if (loadingProj || (projectId && isLoading)) return <LoadingState label="Loading simulation comparison..." />;
  if (projects.length === 0) return <EmptyState title="No projects yet" description="Create a decision project and run scenarios to compare future outcomes." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const currency = cmp?.currency || "USD";
  const scenarios = (cmp?.scenarios || []).filter((s: any) => s.summary);
  const exportRunId = mcScenario?.mc_run_id || targetExplainRunId || scenarios[0]?.det_run_id;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Future Comparison</h1>
          <p className="text-sm text-[#94a3b8]">Compare simulated outcomes, P10/P50/P90 uncertainty, risk drivers, and attribution.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Select value={projectId} onChange={(e) => setProjectId(e.target.value)} className="w-60">
            {projects.map((p: any) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </Select>
          {exportRunId && (
            <>
              <Button variant="secondary" size="sm" onClick={() => downloadExport(`/v1/runs/${exportRunId}/export/csv`, `futurescape-${exportRunId.slice(0, 8)}.csv`)}>
                <FileSpreadsheet className="h-3.5 w-3.5" /> CSV
              </Button>
              <Button size="sm" onClick={() => downloadExport(`/v1/runs/${exportRunId}/export/pdf`, `futurescape-brief-${exportRunId.slice(0, 8)}.pdf`)}>
                <Download className="h-3.5 w-3.5" /> PDF Brief
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Scenario Cards */}
      <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {(cmp?.scenarios || []).map((s: any) => {
          const sum = s.summary;
          const d = s.deltas_vs_baseline;
          const tone =
            s.scenario_type === "baseline"
              ? "neutral"
              : s.scenario_type === "optimistic"
              ? "success"
              : s.scenario_type === "downside"
              ? "warning"
              : s.scenario_type === "stress_test"
              ? "danger"
              : "accent";
          return (
            <Card key={s.scenario_id} className="p-4 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="text-sm font-semibold leading-tight">{s.name}</div>
                <Badge tone={tone}>{s.scenario_type.replace("_", " ")}</Badge>
              </div>
              {sum ? (
                <div className="space-y-2 text-xs">
                  <div>
                    <div className="text-[#64748b]">Cumulative Net Profit</div>
                    <div className="text-xl font-mono font-bold tabular-nums">{formatCurrency(sum.total_net_profit, currency)}</div>
                    {!s.is_baseline && d && (
                      <div className={`font-mono text-[11px] ${d.total_net_profit >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                        {d.total_net_profit >= 0 ? "+" : ""}{formatCurrency(d.total_net_profit, currency)} vs baseline
                      </div>
                    )}
                  </div>
                  <div className="grid grid-cols-2 gap-2 pt-2 border-t border-[#233047] font-mono">
                    <div>
                      <span className="text-[#64748b] block text-[10px] font-sans">Revenue</span>
                      {formatCurrency(sum.total_revenue, currency, true)}
                    </div>
                    <div>
                      <span className="text-[#64748b] block text-[10px] font-sans">Ending Cust.</span>
                      {formatNumber(sum.ending_customers, 0)}
                    </div>
                    <div>
                      <span className="text-[#64748b] block text-[10px] font-sans">Net Margin</span>
                      {formatPct(sum.net_margin_pct)}
                    </div>
                    <div>
                      <span className="text-[#64748b] block text-[10px] font-sans">Ending Cash</span>
                      {formatCurrency(sum.ending_cash, currency, true)}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="text-xs text-[#64748b] py-4">Not yet executed. Run in Studio.</div>
              )}
            </Card>
          );
        })}
      </div>

      {/* Time-Series Comparison */}
      <div className="space-y-2">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div className="flex gap-1.5">
            {(["net_profit", "revenue", "cash", "customers"] as const).map((m) => (
              <button
                key={m}
                onClick={() => setSelectedMetric(m)}
                className={`px-3 py-1 rounded-md text-xs font-medium cursor-pointer transition-colors ${
                  selectedMetric === m ? "bg-blue-600 text-white" : "bg-[#151e2e] border border-[#233047] text-[#94a3b8] hover:text-white"
                }`}
              >
                {m.replace("_", " ")}
              </button>
            ))}
          </div>
          {mcScenario && (
            <span className="text-[11px] font-mono text-[#64748b]">
              Monte Carlo: {mcScenario.monte_carlo.iterations} iterations • seed {mcScenario.monte_carlo.random_seed}
            </span>
          )}
        </div>

        <div className="grid lg:grid-cols-2 gap-4">
          <ScenarioSeriesChart
            scenarios={scenarios}
            metricKey={selectedMetric}
            currency={currency}
            title={`Scenario Comparison — ${selectedMetric.replace("_", " ").toUpperCase()}`}
            subtitle="Deterministic monthly projections across all executed scenarios"
          />
          {mcScenario ? (
            <UncertaintyBandChart
              bands={mcScenario.monte_carlo.monthly_bands}
              metricPrefix={selectedMetric === "net_profit" ? "profit" : selectedMetric}
              currency={currency}
              title={`Uncertainty Bands (P10 / P50 / P90) — ${mcScenario.name}`}
              subtitle="80% simulated interval conditioned on input probability distributions"
            />
          ) : (
            <Card className="p-6 flex items-center justify-center text-xs text-[#64748b]">
              Run a Monte Carlo simulation in Studio to display P10/P50/P90 uncertainty bands.
            </Card>
          )}
        </div>
      </div>

      {/* Why Did This Change? Attribution Panel */}
      {explainData?.explanation && (
        <Card className="p-5 space-y-3 border-blue-500/30">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h2 className="text-sm font-semibold flex items-center gap-2">
              <HelpCircle className="h-4 w-4 text-blue-400" /> Why Did This Change? ({explainData.scenario_name} vs Baseline)
            </h2>
            <Badge tone="accent">Engine Attribution</Badge>
          </div>
          <p className="text-sm text-[#cbd5e1] leading-relaxed">{explainData.explanation.narrative}</p>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-2">
            {(explainData.explanation.drivers || []).map((d: any) => (
              <div key={d.parameter} className="rounded-lg bg-[#0f1522] border border-[#233047] p-3 text-xs font-mono">
                <div className="text-[#94a3b8] text-[11px]">{d.parameter}</div>
                <div className="mt-1">{d.baseline_value} → {d.scenario_value}</div>
                <div className={`mt-1 font-semibold ${d.isolated_profit_impact >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {d.isolated_profit_impact >= 0 ? "+" : ""}{formatCurrency(d.isolated_profit_impact, currency)} profit
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Monte Carlo Distribution + Sensitivity Tornado */}
      <div className="grid lg:grid-cols-2 gap-4">
        {mcScenario?.monte_carlo?.histograms?.total_net_profit && (
          <DistributionHistogram
            bins={mcScenario.monte_carlo.histograms.total_net_profit}
            currency={currency}
            title="Cumulative Net Profit Distribution"
            subtitle={`Breach prob (< target): ${((mcScenario.monte_carlo.metrics?.total_net_profit?.breach_probability || 0) * 100).toFixed(1)}% • P10 ${formatCurrency(mcScenario.monte_carlo.metrics?.total_net_profit?.p10, currency)} • P50 ${formatCurrency(mcScenario.monte_carlo.metrics?.total_net_profit?.p50, currency)} • P90 ${formatCurrency(mcScenario.monte_carlo.metrics?.total_net_profit?.p90, currency)}`}
          />
        )}
        {cmp?.sensitivity?.tornado && (
          <TornadoChart bars={cmp.sensitivity.tornado} currency={currency} baselineValue={cmp.sensitivity.baseline_value} />
        )}
      </div>

      {/* Price Sweep + Risk Drivers */}
      {cmp?.sweep?.points && (
        <PriceSweepChart points={cmp.sweep.points} currency={currency} optimal={cmp.sweep.optimal_profit_point} />
      )}

      {/* Honest Uncertainty & Model Limitations Warning */}
      <Card className="p-4 border-amber-500/30 bg-amber-950/15 flex items-start gap-3">
        <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
        <div className="text-xs text-amber-100/90 space-y-1">
          <div className="font-semibold">Estimates & Model Limitations</div>
          <p>
            All simulated figures above are conditional estimates calculated from your model equations, input assumptions, and random seed —
            <strong> not guaranteed predictions</strong>. Constant price elasticity does not capture competitor retaliation or non-linear demand cliffs beyond tested ranges.
          </p>
        </div>
      </Card>
    </div>
  );
}

export default function ComparisonPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading Future Comparison..." />}>
      <ComparisonInner />
    </Suspense>
  );
}
