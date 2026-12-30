"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Brain, Download, FileText, Plus, ShieldCheck, Upload } from "lucide-react";
import { apiFetch, downloadExport } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/format";
import { Badge, Button, Card, Input, LoadingState, Select, Textarea } from "@/components/ui/Primitives";

function verdictTone(label: string): "success" | "warning" | "danger" | "neutral" {
  if (label === "PROMISING") return "success";
  if (label === "PROMISING WITH RISKS") return "warning";
  if (label === "HIGH RISK") return "danger";
  return "neutral";
}

export default function ViabilityPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"analyze" | "ml" | "history">("analyze");

  const { data: listData, isLoading } = useQuery({ queryKey: ["viability-analyses"], queryFn: () => apiFetch("/v1/viability/analyses") });
  const { data: mlData } = useQuery({ queryKey: ["ml-models"], queryFn: () => apiFetch("/v1/viability/ml/models") });

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [capital, setCapital] = useState("2500000");
  const [rev, setRev] = useState("450000");
  const [fixed, setFixed] = useState("380000");
  const [varPct, setVarPct] = useState("25");
  const [mktg, setMktg] = useState("90000");
  const [growth, setGrowth] = useState("10");
  const [churn, setChurn] = useState("4");
  const [cac, setCac] = useState("4500");
  const [arpu, setArpu] = useState("1800");
  const [docFile, setDocFile] = useState<File | null>(null);
  const [selected, setSelected] = useState<any>(null);

  // Source form
  const [srcName, setSrcName] = useState("");
  const [srcUrl, setSrcUrl] = useState("");
  const [srcFinding, setSrcFinding] = useState("");
  const [srcType, setSrcType] = useState("verified");

  // ML training form
  const [mlFile, setMlFile] = useState<File | null>(null);
  const [mlName, setMlName] = useState("");
  const [mlTarget, setMlTarget] = useState("");
  const [mlTask, setMlTask] = useState("classification");
  const [mlAlgo, setMlAlgo] = useState("random_forest");
  const [mlConsent, setMlConsent] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const runMut = useMutation({
    mutationFn: () =>
      apiFetch("/v1/viability/analyses", {
        method: "POST",
        body: JSON.stringify({
          title,
          description,
          currency,
          inputs: {
            available_capital: capital !== "" ? Number(capital) : null,
            monthly_revenue: rev !== "" ? Number(rev) : null,
            monthly_fixed_costs: fixed !== "" ? Number(fixed) : null,
            variable_cost_pct: varPct !== "" ? Number(varPct) : null,
            monthly_marketing: mktg !== "" ? Number(mktg) : null,
            monthly_growth_pct: growth !== "" ? Number(growth) : null,
            monthly_churn_pct: churn !== "" ? Number(churn) : null,
            cac: cac !== "" ? Number(cac) : null,
            arpu: arpu !== "" ? Number(arpu) : null,
          },
        }),
      }),
    onSuccess: async (created) => {
      setErr(null);
      let finalDocMsg = "";
      if (docFile) {
        const fd = new FormData();
        fd.append("file", docFile);
        const up = await apiFetch(`/v1/viability/analyses/${created.id}/upload-doc`, { method: "POST", body: fd });
        finalDocMsg = ` & extracted ${up.extracted_chars} chars from ${up.filename}`;
        setDocFile(null);
      }
      setSelected(created);
      setMsg(`Assessment completed: ${created.assessment_label}${finalDocMsg}`);
      qc.invalidateQueries({ queryKey: ["viability-analyses"] });
    },
    onError: (e: any) => setErr(e.message),
  });

  const srcMut = useMutation({
    mutationFn: () =>
      apiFetch(`/v1/viability/analyses/${active?.id}/sources`, {
        method: "POST",
        body: JSON.stringify({ source_name: srcName, source_url: srcUrl, finding: srcFinding, evidence_type: srcType }),
      }),
    onSuccess: () => {
      setSrcName("");
      setSrcUrl("");
      setSrcFinding("");
      qc.invalidateQueries({ queryKey: ["viability-analyses"] });
    },
  });

  const trainMut = useMutation({
    mutationFn: () => {
      if (!mlFile) throw new Error("Choose a labelled CSV/XLSX dataset first.");
      const fd = new FormData();
      fd.append("file", mlFile);
      fd.append("name", mlName || mlFile.name);
      fd.append("target_column", mlTarget);
      fd.append("task_type", mlTask);
      fd.append("algorithm", mlAlgo);
      fd.append("training_consent", String(mlConsent));
      return apiFetch("/v1/viability/ml/train", { method: "POST", body: fd, timeoutMs: 30000 });
    },
    onSuccess: (r) => {
      setErr(null);
      setMsg(`ML pipeline finished with status: ${r.status}`);
      qc.invalidateQueries({ queryKey: ["ml-models"] });
    },
    onError: (e: any) => setErr(e.message),
  });

  if (isLoading) return <LoadingState label="Loading Business Viability Engine..." />;

  const analyses = listData?.analyses || [];
  const active = selected || analyses[0] || null;
  const sc = active?.scenarios;
  const chartData =
    sc?.baseline?.series?.map((pt: any, idx: number) => ({
      label: pt.label,
      Baseline: pt.cash,
      Optimistic: sc.optimistic?.series?.[idx]?.cash,
      Pessimistic: sc.pessimistic?.series?.[idx]?.cash,
    })) || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <ShieldCheck className="h-6 w-6 text-pink-400" /> AI Business Viability &amp; Research Engine
          </h1>
          <p className="text-sm text-[#a5b4fc]/85">
            Evidence-based viability scoring, PDF/CSV/XLSX extraction, cited research, Monte Carlo scenarios &amp; real scikit-learn ML registry.
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "analyze", label: "Business Analysis" },
            { id: "ml", label: "ML Model Insights" },
            { id: "history", label: `History (${analyses.length})` },
          ].map((t) => (
            <Button key={t.id} size="sm" variant={tab === t.id ? "primary" : "secondary"} onClick={() => setTab(t.id as any)}>
              {t.label}
            </Button>
          ))}
        </div>
      </div>

      {msg && <div className="rounded-xl border border-emerald-400/35 bg-emerald-950/20 px-4 py-2 text-xs text-emerald-200">{msg}</div>}
      {err && <div className="rounded-xl border border-rose-500/35 bg-rose-950/25 px-4 py-2 text-xs text-rose-200">{err}</div>}

      {tab === "analyze" && (
        <div className="space-y-6">
          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold flex items-center gap-2"><FileText className="h-4 w-4 text-cyan-400" /> New Guided Business Viability Analysis</h2>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                runMut.mutate();
              }}
              className="space-y-3"
            >
              <div className="grid sm:grid-cols-3 gap-3">
                <Input className="sm:col-span-2" required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Business / Startup Title (e.g., B2B SaaS Inventory Tool for India SMEs)" />
                <Select value={currency} onChange={(e) => setCurrency(e.target.value)}>
                  <option value="INR">INR</option>
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                  <option value="GBP">GBP</option>
                </Select>
              </div>
              <Textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Describe your idea, product, target market, business model, and stage..." />
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5 text-xs">
                <div><label className="text-[#a5b4fc]">Capital</label><Input type="number" step="any" value={capital} onChange={(e) => setCapital(e.target.value)} /></div>
                <div><label className="text-[#a5b4fc]">Monthly Rev</label><Input type="number" step="any" value={rev} onChange={(e) => setRev(e.target.value)} /></div>
                <div><label className="text-[#a5b4fc]">Fixed Costs/mo</label><Input type="number" step="any" value={fixed} onChange={(e) => setFixed(e.target.value)} /></div>
                <div><label className="text-[#a5b4fc]">Var Cost %</label><Input type="number" step="any" value={varPct} onChange={(e) => setVarPct(e.target.value)} /></div>
                <div><label className="text-[#a5b4fc]">Marketing/mo</label><Input type="number" step="any" value={mktg} onChange={(e) => setMktg(e.target.value)} /></div>
                <div><label className="text-[#a5b4fc]">Growth %/mo</label><Input type="number" step="any" value={growth} onChange={(e) => setGrowth(e.target.value)} /></div>
                <div><label className="text-[#a5b4fc]">Churn %/mo</label><Input type="number" step="any" value={churn} onChange={(e) => setChurn(e.target.value)} /></div>
                <div><label className="text-[#a5b4fc]">CAC</label><Input type="number" step="any" value={cac} onChange={(e) => setCac(e.target.value)} /></div>
                <div><label className="text-[#a5b4fc]">Monthly ARPU</label><Input type="number" step="any" value={arpu} onChange={(e) => setArpu(e.target.value)} /></div>
                <div>
                  <label className="text-[#a5b4fc]">Pitch/Plan (PDF/CSV/XLSX)</label>
                  <input type="file" accept=".pdf,.csv,.xlsx" onChange={(e) => setDocFile(e.target.files?.[0] || null)} className="block w-full text-[11px] text-[#a5b4fc] mt-1" />
                </div>
              </div>
              <Button type="submit" disabled={runMut.isPending}>
                <Upload className="h-3.5 w-3.5" /> {runMut.isPending ? "Evaluating..." : "Run Viability Assessment"}
              </Button>
            </form>
          </Card>

          {active && (
            <div className="space-y-4">
              <Card className="p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h2 className="text-lg font-bold">{active.title}</h2>
                      <Badge tone={verdictTone(active.assessment_label)}>{active.assessment_label}</Badge>
                      {active.viability_score !== null && <Badge tone="accent">Score: {active.viability_score}/100</Badge>}
                    </div>
                    <p className="text-xs text-[#a5b4fc] mt-1">
                      Industry: {active.industry} • Model: {active.business_model} • Geography: {active.geography} • Stage: {active.stage} • Confidence: {active.confidence_level}
                    </p>
                  </div>
                  <Button variant="secondary" size="sm" onClick={() => downloadExport(`/v1/viability/analyses/${active.id}/export-pdf`, `viability-${active.id.slice(0, 8)}.pdf`)}>
                    <Download className="h-3.5 w-3.5" /> Export PDF Report
                  </Button>
                </div>

                {active.metrics && Object.keys(active.metrics).length > 0 && (
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
                    {[
                      ["Gross Margin", active.metrics.gross_margin_pct !== null ? `${active.metrics.gross_margin_pct}%` : "Unavailable"],
                      ["Monthly Burn", formatCurrency(active.metrics.monthly_burn, active.currency)],
                      ["Runway", active.metrics.runway_months >= 999 ? "Cash+" : `${active.metrics.runway_months} mo`],
                      ["Break-Even Rev", formatCurrency(active.metrics.breakeven_monthly_revenue, active.currency)],
                      ["LTV:CAC", active.metrics.ltv_cac_ratio ? `${active.metrics.ltv_cac_ratio}x` : "Unavailable"],
                      ["Payback", active.metrics.payback_months ? `${active.metrics.payback_months} mo` : "Unavailable"],
                      ["Shortage Risk", `${((active.metrics.cash_shortage_probability || 0) * 100).toFixed(1)}%`],
                      ["Funding Buffer", formatCurrency(active.metrics.funding_needed_pessimistic, active.currency)],
                    ].map(([k, v]) => (
                      <div key={k as string} className="rounded-xl bg-[#0b091c]/80 border border-[#8b5cf6]/25 p-3">
                        <div className="text-[10px] font-sans uppercase text-[#7c7aa8]">{k}</div>
                        <div className="text-base font-bold text-cyan-300 mt-0.5">{v}</div>
                      </div>
                    ))}
                  </div>
                )}

                {chartData.length > 0 && (
                  <div className="h-[240px] w-full pt-2">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={chartData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(139,92,246,0.16)" />
                        <XAxis dataKey="label" stroke="#7c7aa8" tick={{ fontSize: 11 }} />
                        <YAxis stroke="#7c7aa8" tick={{ fontSize: 11 }} tickFormatter={(v) => formatCurrency(v, active.currency, true)} />
                        <Tooltip formatter={(v: any) => formatCurrency(Number(v), active.currency)} />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Line type="monotone" dataKey="Optimistic" stroke="#34d399" strokeWidth={2} dot={false} />
                        <Line type="monotone" dataKey="Baseline" stroke="#8b5cf6" strokeWidth={2.5} dot={false} />
                        <Line type="monotone" dataKey="Pessimistic" stroke="#ec4899" strokeWidth={2} dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}

                {/* Research Sources */}
                <div className="pt-3 border-t border-[#8b5cf6]/20 space-y-2">
                  <div className="text-xs font-semibold">Research Sources &amp; Evidence Attribution</div>
                  {(active.sources || []).map((s: any) => (
                    <div key={s.id} className="rounded-lg bg-[#0b091c]/75 border border-[#8b5cf6]/20 px-3 py-2 text-xs flex flex-wrap justify-between gap-2">
                      <div>
                        <Badge tone={s.evidence_type === "verified" ? "success" : s.evidence_type === "assumption" ? "warning" : "neutral"}>{s.evidence_type}</Badge>
                        <span className="font-semibold ml-2">{s.source_name}</span>
                        <span className="text-[#a5b4fc] ml-2">{s.finding}</span>
                      </div>
                      <span className="font-mono text-[10px] text-[#7c7aa8]">{s.retrieved_date}</span>
                    </div>
                  ))}
                  <form onSubmit={(e) => { e.preventDefault(); srcMut.mutate(); }} className="grid sm:grid-cols-5 gap-2 pt-2">
                    <Input required value={srcName} onChange={(e) => setSrcName(e.target.value)} placeholder="Source name" />
                    <Input value={srcUrl} onChange={(e) => setSrcUrl(e.target.value)} placeholder="URL (optional)" />
                    <Input required className="sm:col-span-2" value={srcFinding} onChange={(e) => setSrcFinding(e.target.value)} placeholder="Key finding / cited statistic" />
                    <div className="flex gap-1.5">
                      <Select value={srcType} onChange={(e) => setSrcType(e.target.value)}>
                        <option value="verified">verified</option>
                        <option value="user_provided">user</option>
                        <option value="model_estimate">estimate</option>
                        <option value="assumption">assumption</option>
                      </Select>
                      <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /></Button>
                    </div>
                  </form>
                </div>
              </Card>
            </div>
          )}
        </div>
      )}

      {tab === "ml" && (
        <div className="space-y-4">
          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold flex items-center gap-2"><Brain className="h-4 w-4 text-purple-400" /> Train Real scikit-learn Model (No Synthetic Fakes)</h2>
            <p className="text-xs text-[#a5b4fc]">
              Upload a labelled CSV/XLSX dataset (minimum 30 rows; 2+ classes for classification). Evaluated against a dummy baseline with reproducible seed.
            </p>
            <form onSubmit={(e) => { e.preventDefault(); trainMut.mutate(); }} className="grid sm:grid-cols-3 gap-3 text-xs">
              <Input required value={mlName} onChange={(e) => setMlName(e.target.value)} placeholder="Model name" />
              <Input required value={mlTarget} onChange={(e) => setMlTarget(e.target.value)} placeholder="Target column (exact name)" />
              <Select value={mlTask} onChange={(e) => setMlTask(e.target.value)}>
                <option value="classification">Classification (survival / churn)</option>
                <option value="regression">Regression (revenue / demand)</option>
              </Select>
              <Select value={mlAlgo} onChange={(e) => setMlAlgo(e.target.value)}>
                <option value="random_forest">Random Forest</option>
                <option value="gradient_boosting">Gradient Boosting</option>
                <option value="logistic_regression">Logistic Regression</option>
                <option value="ridge">Ridge Regression</option>
              </Select>
              <input type="file" accept=".csv,.xlsx" onChange={(e) => setMlFile(e.target.files?.[0] || null)} className="text-xs text-[#a5b4fc]" />
              <Button type="submit" disabled={trainMut.isPending || !mlConsent}>Train &amp; Evaluate</Button>
              <label className="sm:col-span-3 flex items-center gap-2 text-xs cursor-pointer">
                <input type="checkbox" checked={mlConsent} onChange={(e) => setMlConsent(e.target.checked)} />
                <span>I confirm I am authorized to use this labelled dataset for model training inside this organization only.</span>
              </label>
            </form>
          </Card>

          <div className="space-y-3">
            {(mlData?.models || []).map((m: any) => (
              <Card key={m.id} className="p-4 text-xs space-y-2">
                <div className="flex flex-wrap justify-between gap-2">
                  <div className="font-semibold text-sm">{m.name} <span className="font-mono text-[#a5b4fc]">({m.algorithm}, {m.task_type})</span></div>
                  <Badge tone={m.status === "trained" ? "success" : "warning"}>{m.status}</Badge>
                </div>
                <div className="font-mono text-[#a5b4fc]">Rows: {m.row_count} • Split: {m.split_strategy} • Target: {m.target_column} • Seed: {m.random_seed}</div>
                {m.metrics && Object.keys(m.metrics).length > 0 && (
                  <div className="flex flex-wrap gap-3 font-mono text-cyan-300">
                    {Object.entries(m.metrics).map(([k, v]: any) => (
                      <span key={k}>{k}: {v} (base: {m.baseline_metrics?.[k] ?? "—"})</span>
                    ))}
                  </div>
                )}
              </Card>
            ))}
          </div>
        </div>
      )}

      {tab === "history" && (
        <div className="grid md:grid-cols-2 gap-4">
          {analyses.map((a: any) => (
            <Card key={a.id} className="p-4 space-y-2">
              <div className="flex justify-between gap-2">
                <span className="font-semibold text-sm">{a.title}</span>
                <Badge tone={verdictTone(a.assessment_label)}>{a.assessment_label}</Badge>
              </div>
              <div className="text-xs text-[#7c7aa8]">{a.industry} • {a.geography} • {formatDate(a.created_at)}</div>
              <Button size="sm" variant="secondary" onClick={() => { setSelected(a); setTab("analyze"); }}>Open Analysis</Button>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
