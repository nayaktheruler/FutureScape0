"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Database,
  FolderKanban,
  GitBranch,
  Plus,
  ShieldCheck,
  Users,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { Badge, Button, Card, ErrorState, LoadingState } from "@/components/ui/Primitives";

export default function OverviewPage() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["overview"],
    queryFn: () => apiFetch("/v1/overview"),
  });

  if (isLoading) return <LoadingState label="Loading workspace overview..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const k = data.kpis;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Decision Control Overview</h1>
          <p className="text-sm text-[#94a3b8]">
            {data.organization.name} • Live counts from your isolated organization database
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/comparison">
            <Button variant="secondary" size="sm">
              <BarChart3 className="h-4 w-4" /> Future Comparison
            </Button>
          </Link>
          <Link href="/projects/new">
            <Button size="sm">
              <Plus className="h-4 w-4" /> New Decision Project
            </Button>
          </Link>
        </div>
      </div>

      {/* Live KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: "Projects", val: k.projects, icon: FolderKanban },
          { label: "Datasets", val: k.datasets, icon: Database },
          { label: "Scenarios", val: k.scenarios, icon: GitBranch },
          { label: "Total Runs", val: k.runs_total, icon: Activity },
          { label: "Succeeded", val: k.runs_succeeded, icon: BarChart3 },
          { label: "Members", val: k.members, icon: Users },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <Card key={item.label} className="p-4">
              <div className="flex items-center justify-between text-[#64748b] mb-2">
                <span className="text-[11px] font-medium uppercase tracking-wider">{item.label}</span>
                <Icon className="h-3.5 w-3.5" />
              </div>
              <div className="text-2xl font-bold font-mono tabular-nums">{item.val}</div>
            </Card>
          );
        })}
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Recent Projects */}
        <Card className="p-5 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold">Recent Decision Projects</h2>
            <Link href="/projects" className="text-xs text-blue-400 hover:underline flex items-center gap-1">
              View all <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          {data.recent_projects.length === 0 ? (
            <div className="py-10 text-center text-xs text-[#64748b]">
              No decision projects yet. Create your first project to start modeling.
            </div>
          ) : (
            <div className="space-y-2.5">
              {data.recent_projects.map((p: any) => (
                <Link
                  key={p.id}
                  href={`/projects/${p.id}`}
                  className="flex items-center justify-between gap-4 rounded-lg border border-[#233047] bg-[#0f1522] p-3.5 hover:border-[#3b82f6]/50 transition-colors"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium truncate">{p.name}</span>
                      {p.is_synthetic_demo && <Badge tone="warning">Synthetic</Badge>}
                    </div>
                    <div className="text-xs text-[#64748b] mt-0.5">
                      Horizon: {p.planning_horizon_months} mo • Currency: {p.currency} • Updated {formatDate(p.updated_at)}
                    </div>
                  </div>
                  <Badge tone={p.status === "approved" ? "success" : "accent"}>{p.status}</Badge>
                </Link>
              ))}
            </div>
          )}
        </Card>

        {/* Recent Audit Events */}
        <Card className="p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-emerald-400" /> Governance Feed
            </h2>
            <Link href="/audit" className="text-xs text-blue-400 hover:underline">
              Audit log
            </Link>
          </div>
          <div className="space-y-2.5">
            {data.recent_audit.length === 0 ? (
              <div className="text-xs text-[#64748b] py-6 text-center">No audit events recorded yet.</div>
            ) : (
              data.recent_audit.map((a: any) => (
                <div key={a.id} className="rounded-lg bg-[#0f1522] border border-[#233047] px-3 py-2 text-xs">
                  <div className="font-mono text-blue-300 text-[11px]">{a.action}</div>
                  <div className="text-[#64748b] mt-0.5 truncate">
                    {a.actor_email} • {formatDate(a.created_at)}
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>

      {/* Recent Runs */}
      <Card className="p-5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold">Recent Simulation Runs</h2>
          <Link href="/studio" className="text-xs text-blue-400 hover:underline">
            Open Control Room
          </Link>
        </div>
        {data.recent_runs.length === 0 ? (
          <div className="text-xs text-[#64748b] py-6 text-center">No runs executed yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-[#64748b] border-b border-[#233047]">
                  <th className="py-2 pr-4 font-medium">Run ID</th>
                  <th className="py-2 pr-4 font-medium">Method</th>
                  <th className="py-2 pr-4 font-medium">Iterations</th>
                  <th className="py-2 pr-4 font-medium">Status</th>
                  <th className="py-2 font-medium">Created</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_runs.map((r: any) => (
                  <tr key={r.id} className="border-b border-[#233047]/60">
                    <td className="py-2.5 pr-4 font-mono text-[#cbd5e1]">{r.id.slice(0, 8)}</td>
                    <td className="py-2.5 pr-4 uppercase font-mono text-[11px]">{r.run_type}</td>
                    <td className="py-2.5 pr-4 font-mono tabular-nums">{r.iterations}</td>
                    <td className="py-2.5 pr-4">
                      <Badge tone={r.status === "SUCCEEDED" ? "success" : r.status === "FAILED" ? "danger" : "warning"}>
                        {r.status}
                      </Badge>
                    </td>
                    <td className="py-2.5 text-[#64748b]">{formatDate(r.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
