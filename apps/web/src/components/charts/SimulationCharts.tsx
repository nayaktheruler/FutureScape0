"use client";

import React from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatCurrency, formatNumber } from "@/lib/format";

const TOOLTIP_STYLE = {
  backgroundColor: "#0e0b24",
  border: "1px solid rgba(139, 92, 246, 0.4)",
  borderRadius: 10,
  fontSize: 12,
  color: "#f5f3ff",
};

export function ScenarioSeriesChart({
  scenarios,
  metricKey,
  currency = "USD",
  title,
  subtitle,
}: {
  scenarios: Array<{ name: string; scenario_type: string; monthly_series: any[] }>;
  metricKey: "revenue" | "net_profit" | "cash" | "customers";
  currency?: string;
  title: string;
  subtitle: string;
}) {
  const colors = ["#94a3b8", "#ec4899", "#22d3ee", "#8b5cf6", "#34d399"];
  const maxLen = Math.max(0, ...scenarios.map((s) => s.monthly_series?.length || 0));
  const data = Array.from({ length: maxLen }, (_, idx) => {
    const row: Record<string, any> = { label: `M${idx + 1}` };
    scenarios.forEach((s) => {
      const pt = s.monthly_series?.[idx];
      if (pt) row[s.name] = pt[metricKey];
    });
    return row;
  });

  const isCurr = metricKey !== "customers";

  return (
    <div className="rounded-xl border border-[#233047] bg-[#151e2e] p-4">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-[#f1f5f9]">{title}</h3>
        <p className="text-xs text-[#64748b]">{subtitle}</p>
      </div>
      <div className="h-[260px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="label" stroke="#64748b" tick={{ fontSize: 11 }} />
            <YAxis
              stroke="#64748b"
              tick={{ fontSize: 11 }}
              tickFormatter={(v) => (isCurr ? formatCurrency(v, currency, true) : formatNumber(v))}
            />
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              formatter={(v: any) => (isCurr ? formatCurrency(Number(v), currency) : formatNumber(Number(v), 1))}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {metricKey === "net_profit" && <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 4" />}
            {scenarios.map((s, i) => (
              <Line
                key={s.name}
                type="monotone"
                dataKey={s.name}
                stroke={colors[i % colors.length]}
                strokeWidth={s.scenario_type === "baseline" ? 2 : 2.2}
                strokeDasharray={s.scenario_type === "baseline" ? "5 4" : undefined}
                dot={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function UncertaintyBandChart({
  bands,
  metricPrefix = "profit",
  currency = "USD",
  title,
  subtitle,
}: {
  bands: any[];
  metricPrefix?: "profit" | "revenue" | "cash" | "customers";
  currency?: string;
  title: string;
  subtitle: string;
}) {
  const data = (bands || []).map((b) => ({
    label: b.label,
    p10: b[`${metricPrefix}_p10`],
    band: Number((b[`${metricPrefix}_p90`] - b[`${metricPrefix}_p10`]).toFixed(2)),
    p50: b[`${metricPrefix}_p50`],
    p90: b[`${metricPrefix}_p90`],
  }));
  const isCurr = metricPrefix !== "customers";

  return (
    <div className="rounded-xl border border-[#233047] bg-[#151e2e] p-4">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-[#f1f5f9]">{title}</h3>
        <p className="text-xs text-[#64748b]">{subtitle}</p>
      </div>
      <div className="h-[260px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="label" stroke="#64748b" tick={{ fontSize: 11 }} />
            <YAxis
              stroke="#64748b"
              tick={{ fontSize: 11 }}
              tickFormatter={(v) => (isCurr ? formatCurrency(v, currency, true) : formatNumber(v))}
            />
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              formatter={(v: any, name: string) => {
                if (name === "band") return null;
                return [isCurr ? formatCurrency(Number(v), currency) : formatNumber(Number(v), 1), name.toUpperCase()];
              }}
            />
            <Area type="monotone" dataKey="p90" stroke="#3b82f6" strokeOpacity={0.35} fill="#3b82f6" fillOpacity={0.12} name="P90 (Upside)" />
            <Area type="monotone" dataKey="p50" stroke="#3b82f6" strokeWidth={2.5} fill="#3b82f6" fillOpacity={0.05} name="P50 (Median)" />
            <Area type="monotone" dataKey="p10" stroke="#f59e0b" strokeOpacity={0.7} fill="#0b0f17" fillOpacity={0.45} name="P10 (Downside)" />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function TornadoChart({
  bars,
  currency = "USD",
  baselineValue,
}: {
  bars: any[];
  currency?: string;
  baselineValue: number;
}) {
  const data = (bars || []).slice(0, 8).map((b) => ({
    label: b.label,
    deltaLow: b.delta_low,
    deltaHigh: b.delta_high,
    swing: b.swing,
  }));

  return (
    <div className="rounded-xl border border-[#233047] bg-[#151e2e] p-4">
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[#f1f5f9]">Sensitivity Tornado (±20% Input Swing)</h3>
          <p className="text-xs text-[#64748b]">
            Impact on Cumulative Net Profit vs baseline ({formatCurrency(baselineValue, currency)})
          </p>
        </div>
      </div>
      <div className="h-[280px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 4, right: 20, left: 20, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" horizontal={false} />
            <XAxis
              type="number"
              stroke="#64748b"
              tick={{ fontSize: 11 }}
              tickFormatter={(v) => formatCurrency(v, currency, true)}
            />
            <YAxis type="category" dataKey="label" width={125} stroke="#94a3b8" tick={{ fontSize: 11 }} />
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              formatter={(v: any, name: string) => [formatCurrency(Number(v), currency), name]}
            />
            <ReferenceLine x={0} stroke="#64748b" />
            <Bar dataKey="deltaLow" name="-20% parameter" fill="#f59e0b" radius={[3, 3, 3, 3]} />
            <Bar dataKey="deltaHigh" name="+20% parameter" fill="#3b82f6" radius={[3, 3, 3, 3]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function DistributionHistogram({
  bins,
  currency = "USD",
  title,
  subtitle,
}: {
  bins: any[];
  currency?: string;
  title: string;
  subtitle: string;
}) {
  const data = (bins || []).map((b) => ({
    label: formatCurrency(b.midpoint, currency, true),
    midpoint: b.midpoint,
    pct: Number((b.probability * 100).toFixed(2)),
    count: b.count,
  }));

  return (
    <div className="rounded-xl border border-[#233047] bg-[#151e2e] p-4">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-[#f1f5f9]">{title}</h3>
        <p className="text-xs text-[#64748b]">{subtitle}</p>
      </div>
      <div className="h-[240px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="label" stroke="#64748b" tick={{ fontSize: 10 }} interval="preserveStartEnd" />
            <YAxis stroke="#64748b" tick={{ fontSize: 11 }} tickFormatter={(v) => `${v}%`} />
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              formatter={(v: any, _n: string, item: any) => [`${v}% (${item?.payload?.count} runs)`, "Probability"]}
            />
            <Bar dataKey="pct" radius={[3, 3, 0, 0]}>
              {data.map((entry, idx) => (
                <Cell key={idx} fill={entry.midpoint < 0 ? "#ef4444" : "#3b82f6"} fillOpacity={0.85} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function PriceSweepChart({
  points,
  currency = "USD",
  optimal,
}: {
  points: any[];
  currency?: string;
  optimal?: any;
}) {
  return (
    <div className="rounded-xl border border-[#233047] bg-[#151e2e] p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[#f1f5f9]">Price Parameter Sweep</h3>
          <p className="text-xs text-[#64748b]">Cumulative Net Profit & Revenue curve across tested unit prices</p>
        </div>
        {optimal && (
          <span className="text-xs font-mono rounded-md bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 px-2.5 py-1">
            Peak Profit at {formatCurrency(optimal.param_value, currency)} → {formatCurrency(optimal.total_net_profit, currency)}
          </span>
        )}
      </div>
      <div className="h-[250px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={points} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="param_value" stroke="#64748b" tick={{ fontSize: 11 }} tickFormatter={(v) => formatCurrency(v, currency)} />
            <YAxis stroke="#64748b" tick={{ fontSize: 11 }} tickFormatter={(v) => formatCurrency(v, currency, true)} />
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              labelFormatter={(l) => `Unit Price: ${formatCurrency(Number(l), currency)}`}
              formatter={(v: any, n: string) => [formatCurrency(Number(v), currency), n]}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <Line type="monotone" dataKey="total_revenue" name="Revenue" stroke="#94a3b8" strokeWidth={2} dot={false} />
            <Line type="monotone" dataKey="total_net_profit" name="Net Profit" stroke="#10b981" strokeWidth={2.5} dot={{ r: 3 }} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
