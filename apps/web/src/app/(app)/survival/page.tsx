"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Area, AreaChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Flame, Grid3X3, Play, Save, Users } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatCurrency } from "@/lib/format";
import { Badge, Button, Card, Input, LoadingState } from "@/components/ui/Primitives";

export default function SurvivalPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"survival" | "hiring" | "whatif">("survival");
  const { data: profData, isLoading } = useQuery({
    queryKey: ["startup-profile"],
    queryFn: () => apiFetch("/v1/startup/profile"),
  });

  const [form, setForm] = useState({
    available_capital: 250000,
    monthly_revenue: 42000,
    operating_costs_monthly: 15000,
    marketing_spend_monthly: 9000,
    salaries_monthly: 32000,
    other_obligations_monthly: 0,
    monthly_growth_rate: 0.06,
    monthly_churn_rate: 0.04,
  });
  const [hires, setHires] = useState(2);
  const [salary, setSalary] = useState(72000);
  const [revPerHire, setRevPerHire] = useState(9500);
  const [survRes, setSurvRes] = useState<any>(null);
  const [hireRes, setHireRes] = useState<any>(null);
  const [gridRes, setGridRes] = useState<any>(null);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    if (profData?.profile) {
      const p = profData.profile;
      setForm({
        available_capital: p.available_capital,
        monthly_revenue: p.monthly_revenue,
        operating_costs_monthly: p.operating_costs_monthly,
        marketing_spend_monthly: p.marketing_spend_monthly,
        salaries_monthly: p.salaries_monthly,
        other_obligations_monthly: p.other_obligations_monthly,
        monthly_growth_rate: p.monthly_growth_rate,
        monthly_churn_rate: p.monthly_churn_rate,
      });
    }
  }, [profData]);

  const saveMut = useMutation({
    mutationFn: () =>
      apiFetch("/v1/startup/profile", {
        method: "PUT",
        body: JSON.stringify({
          ...form,
          monthly_expenses:
            form.operating_costs_monthly +
            form.marketing_spend_monthly +
            form.salaries_monthly +
            form.other_obligations_monthly,
        }),
      }),
    onSuccess: () => {
      setMsg("Business profile saved to database.");
      qc.invalidateQueries({ queryKey: ["startup-profile"] });
    },
  });

  const runSurv = useMutation({
    mutationFn: () =>
      apiFetch("/v1/startup/survival", {
        method: "POST",
        body: JSON.stringify({
          available_capital: form.available_capital,
          monthly_revenue: form.monthly_revenue,
          operating_costs: form.operating_costs_monthly,
          marketing_spend: form.marketing_spend_monthly,
          salaries_monthly: form.salaries_monthly,
          other_obligations: form.other_obligations_monthly,
          monthly_growth_rate: form.monthly_growth_rate,
          monthly_churn_rate: form.monthly_churn_rate,
          horizon_months: 18,
          iterations: 1000,
          seed: 42,
        }),
      }),
    onSuccess: (r) => setSurvRes(r.simulation),
  });

  const runHire = useMutation({
    mutationFn: () =>
      apiFetch("/v1/startup/hiring", {
        method: "POST",
        body: JSON.stringify({
          hires_count: Number(hires),
          avg_annual_salary: Number(salary),
          expected_monthly_rev_per_hire: Number(revPerHire),
        }),
      }),
    onSuccess: (r) => setHireRes(r.simulation),
  });

  const runGrid = useMutation({
    mutationFn: () => apiFetch("/v1/startup/what-if", { method: "POST", body: JSON.stringify({ horizon_months: 12 }) }),
    onSuccess: (r) => setGridRes(r.grid),
  });

  useEffect(() => {
    if (profData && !survRes && !runSurv.isPending) {
      runSurv.mutate();
    }
  }, [profData]);

  if (isLoading) return <LoadingState label="Loading Survival & Runway Engine..." />;

  const numField = (key: keyof typeof form, label: string, step = "any") => (
    <div>
      <label className="block text-[11px] text-[#a5b4fc] mb-1">{label}</label>
      <Input
        type="number"
        step={step}
        value={form[key]}
        onChange={(e) => setForm((f) => ({ ...f, [key]: Number(e.target.value) }))}
      />
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Flame className="h-6 w-6 text-pink-400" /> Survival, Runway, Hiring &amp; What-If Lab
          </h1>
          <p className="text-sm text-[#a5b4fc]/85">
            Real NumPy PCG64 Monte Carlo runway prediction, hiring impact modeling, and 125-combination decision grid.
          </p>
        </div>
        <div className="flex gap-1.5">
          {[
            { id: "survival", label: "Survival & Runway", icon: Flame },
            { id: "hiring", label: "Hiring Simulator", icon: Users },
            { id: "whatif", label: "125 What-If Grid", icon: Grid3X3 },
          ].map((t) => {
            const Icon = t.icon;
            return (
              <Button key={t.id} size="sm" variant={tab === t.id ? "primary" : "secondary"} onClick={() => setTab(t.id as any)}>
                <Icon className="h-3.5 w-3.5" /> {t.label}
              </Button>
            );
          })}
        </div>
      </div>

      {/* Editable Persisted Inputs */}
      <Card className="p-5 space-y-4">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {numField("available_capital", "Available Capital ($)")}
          {numField("monthly_revenue", "Monthly Revenue ($)")}
          {numField("salaries_monthly", "Salaries / Mo ($)")}
          {numField("marketing_spend_monthly", "Marketing / Mo ($)")}
          {numField("operating_costs_monthly", "Operating Costs / Mo ($)")}
          {numField("other_obligations_monthly", "Other Obligations / Mo ($)")}
          {numField("monthly_growth_rate", "Monthly Growth (0.06=6%)", "0.005")}
          {numField("monthly_churn_rate", "Monthly Churn (0.04=4%)", "0.005")}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={() => runSurv.mutate()} disabled={runSurv.isPending}>
            <Play className="h-3.5 w-3.5" /> Run Survival Simulation
          </Button>
          <Button size="sm" variant="secondary" onClick={() => saveMut.mutate()} disabled={saveMut.isPending}>
            <Save className="h-3.5 w-3.5" /> Save Baseline to DB
          </Button>
          {msg && <span className="text-xs font-mono text-emerald-300">{msg}</span>}
        </div>
      </Card>

      {tab === "survival" && survRes && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="p-4">
              <div className="text-[11px] uppercase text-[#7c7aa8]">Cash Shortage Risk</div>
              <div className={`text-2xl font-mono font-bold mt-1 ${survRes.cash_shortage_probability > 0.25 ? "text-rose-400" : "text-emerald-300"}`}>
                {(survRes.cash_shortage_probability * 100).toFixed(1)}%
              </div>
              <div className="text-[11px] text-[#7c7aa8]">1,000 Monte Carlo runs</div>
            </Card>
            <Card className="p-4">
              <div className="text-[11px] uppercase text-[#7c7aa8]">P50 Ending Cash (18m)</div>
              <div className="text-2xl font-mono font-bold mt-1 text-cyan-300">{formatCurrency(survRes.ending_cash_p50)}</div>
            </Card>
            <Card className="p-4">
              <div className="text-[11px] uppercase text-[#7c7aa8]">P10 Downside Cash</div>
              <div className="text-2xl font-mono font-bold mt-1 text-pink-300">{formatCurrency(survRes.ending_cash_p10)}</div>
            </Card>
            <Card className="p-4">
              <div className="text-[11px] uppercase text-[#7c7aa8]">P90 Upside Cash</div>
              <div className="text-2xl font-mono font-bold mt-1 text-purple-300">{formatCurrency(survRes.ending_cash_p90)}</div>
            </Card>
          </div>

          <Card className="p-5">
            <h2 className="text-sm font-semibold mb-1">Cash Balance Uncertainty Bands (P10 / P50 / P90)</h2>
            <p className="text-xs text-[#7c7aa8] mb-3">18-month survival projection — Seed {survRes.seed}</p>
            <div className="h-[280px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={survRes.monthly_bands}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(139,92,246,0.16)" />
                  <XAxis dataKey="label" stroke="#7c7aa8" tick={{ fontSize: 11 }} />
                  <YAxis stroke="#7c7aa8" tick={{ fontSize: 11 }} tickFormatter={(v) => formatCurrency(v, "USD", true)} />
                  <Tooltip contentStyle={{ backgroundColor: "#0e0b24", border: "1px solid #8b5cf6", borderRadius: 10, fontSize: 12 }} formatter={(v: any) => formatCurrency(Number(v))} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Area type="monotone" dataKey="p90_cash" name="P90 Optimistic" stroke="#22d3ee" fill="#22d3ee" fillOpacity={0.14} />
                  <Area type="monotone" dataKey="p50_cash" name="P50 Median" stroke="#8b5cf6" strokeWidth={2.5} fill="#8b5cf6" fillOpacity={0.12} />
                  <Area type="monotone" dataKey="p10_cash" name="P10 Worst-Case" stroke="#ec4899" fill="#ec4899" fillOpacity={0.10} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card className="p-5 overflow-x-auto">
            <h2 className="text-sm font-semibold mb-3">Alternative Spending Strategies Comparison</h2>
            <table className="w-full text-xs">
              <thead className="border-b border-[#8b5cf6]/25 text-[#7c7aa8] text-left">
                <tr>
                  <th className="py-2 pr-3">Strategy</th>
                  <th className="py-2 pr-3">Initial Burn</th>
                  <th className="py-2 pr-3">Static Runway</th>
                  <th className="py-2 pr-3">Ending Cash (18m)</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {survRes.strategies.map((s: any) => (
                  <tr key={s.name} className="border-b border-[#8b5cf6]/15 font-mono">
                    <td className="py-2.5 pr-3 font-sans font-medium text-white">{s.name}</td>
                    <td className="py-2.5 pr-3">{formatCurrency(s.monthly_burn)}/mo</td>
                    <td className="py-2.5 pr-3">{s.static_runway_months >= 999 ? "Cash+" : `${s.static_runway_months} mo`}</td>
                    <td className="py-2.5 pr-3 text-cyan-300">{formatCurrency(s.ending_cash)}</td>
                    <td className="py-2.5">
                      <Badge tone={s.cash_shortage ? "danger" : "success"}>{s.cash_shortage ? `Shortage M${s.projected_runway_month}` : "Sustainable"}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </div>
      )}

      {tab === "hiring" && (
        <Card className="p-5 space-y-4">
          <div className="grid sm:grid-cols-4 gap-3 items-end">
            <div><label className="text-[11px] text-[#a5b4fc]">Hires Count (N)</label><Input type="number" min={1} max={50} value={hires} onChange={(e) => setHires(Number(e.target.value))} /></div>
            <div><label className="text-[11px] text-[#a5b4fc]">Avg Annual Salary ($)</label><Input type="number" value={salary} onChange={(e) => setSalary(Number(e.target.value))} /></div>
            <div><label className="text-[11px] text-[#a5b4fc]">Expected Rev / Hire / Mo ($)</label><Input type="number" value={revPerHire} onChange={(e) => setRevPerHire(Number(e.target.value))} /></div>
            <Button onClick={() => runHire.mutate()} disabled={runHire.isPending}>Compare 0 / +{hires} / +{hires * 2}</Button>
          </div>
          {hireRes && (
            <div className="space-y-4">
              <div className="grid md:grid-cols-3 gap-3">
                {hireRes.scenarios.map((s: any) => (
                  <div key={s.label} className="rounded-xl bg-[#0b091c]/85 border border-[#8b5cf6]/25 p-4 space-y-1 text-xs font-mono">
                    <div className="font-sans font-semibold text-sm text-white">{s.label}</div>
                    <div className="text-[#a5b4fc]">Upfront: {formatCurrency(s.upfront_cost)}</div>
                    <div className="text-pink-300">+{formatCurrency(s.added_monthly_payroll)}/mo payroll</div>
                    <div className="text-cyan-300 text-base font-bold pt-1">End Cash: {formatCurrency(s.ending_cash)}</div>
                    <Badge tone={s.sustainable ? "success" : "danger"}>{s.sustainable ? "Sustainable" : `Shortage M${s.cash_shortage_month}`}</Badge>
                  </div>
                ))}
              </div>
              <div className="h-[240px]">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={hireRes.scenarios[0].series.map((pt: any, i: number) => ({
                      label: pt.label,
                      [hireRes.scenarios[0].label]: pt.cash,
                      [hireRes.scenarios[1].label]: hireRes.scenarios[1].series[i].cash,
                      [hireRes.scenarios[2].label]: hireRes.scenarios[2].series[i].cash,
                    }))}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(139,92,246,0.16)" />
                    <XAxis dataKey="label" stroke="#7c7aa8" tick={{ fontSize: 11 }} />
                    <YAxis stroke="#7c7aa8" tick={{ fontSize: 11 }} tickFormatter={(v) => formatCurrency(v, "USD", true)} />
                    <Tooltip contentStyle={{ backgroundColor: "#0e0b24", border: "1px solid #8b5cf6", borderRadius: 10, fontSize: 12 }} formatter={(v: any) => formatCurrency(Number(v))} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey={hireRes.scenarios[0].label} stroke="#22d3ee" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey={hireRes.scenarios[1].label} stroke="#a855f7" strokeWidth={2.2} dot={false} />
                    <Line type="monotone" dataKey={hireRes.scenarios[2].label} stroke="#ec4899" strokeWidth={2.2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </Card>
      )}

      {tab === "whatif" && (
        <Card className="p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold">125-Combination Multi-Parameter What-If Grid</h2>
              <p className="text-xs text-[#7c7aa8]">Sweeps Marketing (0.7×–1.4×) × Price (0.9×–1.2×) × Expenses (0.8×–1.2×)</p>
            </div>
            <Button onClick={() => runGrid.mutate()} disabled={runGrid.isPending}>
              {runGrid.isPending ? "Sweeping 125 combos..." : "Run 125-Combo Grid"}
            </Button>
          </div>
          {gridRes && (
            <div className="space-y-3">
              <div className="flex gap-3 text-xs font-mono">
                <Badge tone="accent">{gridRes.total_combinations} combinations evaluated</Badge>
                <Badge tone="success">{gridRes.profitable_count} cash-positive paths</Badge>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="border-b border-[#8b5cf6]/25 text-[#7c7aa8] text-left">
                    <tr>
                      <th className="py-2 pr-3">Rank</th>
                      <th className="py-2 pr-3">Marketing Mult</th>
                      <th className="py-2 pr-3">Price Mult</th>
                      <th className="py-2 pr-3">Expense Mult</th>
                      <th className="py-2 pr-3">Ending Cash (12m)</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {gridRes.best_combinations.map((c: any, idx: number) => (
                      <tr key={idx} className="border-b border-[#8b5cf6]/15 font-mono">
                        <td className="py-2 pr-3 text-pink-300">#{idx + 1}</td>
                        <td className="py-2 pr-3">{c.marketing_mult}×</td>
                        <td className="py-2 pr-3">{c.price_mult}×</td>
                        <td className="py-2 pr-3">{c.expense_mult}×</td>
                        <td className="py-2 pr-3 text-cyan-300">{formatCurrency(c.ending_cash)}</td>
                        <td className="py-2"><Badge tone={c.cash_shortage ? "danger" : "success"}>{c.cash_shortage ? "Shortage" : "Safe"}</Badge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
