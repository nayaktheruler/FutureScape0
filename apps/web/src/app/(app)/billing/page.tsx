"use client";

import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { Badge, Button, Card, LoadingState, PermissionDeniedState } from "@/components/ui/Primitives";

export default function BillingPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({ queryKey: ["billing"], queryFn: () => apiFetch("/v1/billing") });

  const planMut = useMutation({
    mutationFn: (plan: string) => apiFetch("/v1/billing/plan", { method: "POST", body: JSON.stringify({ plan }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["billing"] }),
  });

  if (isLoading) return <LoadingState label="Loading billing & usage..." />;
  if (error) return <PermissionDeniedState message="Billing & usage quotas require Owner or Admin role." />;

  const u = data.usage;
  const d = data.plan_details;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Billing & Usage Metering</h1>
          <p className="text-sm text-[#94a3b8]">Server-enforced quotas and transparent monthly usage tracking.</p>
        </div>
        <Badge tone="accent">Active Plan: {d.label}</Badge>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: "Seats", used: u.seats_used, limit: d.max_seats },
          { label: "Projects", used: u.projects_used, limit: d.max_projects },
          { label: "Runs (Month)", used: u.runs_this_month, limit: d.max_runs_per_month },
          { label: "AI Calls (Month)", used: u.ai_calls_this_month, limit: d.max_ai_calls_per_month },
        ].map((q) => (
          <Card key={q.label} className="p-4 space-y-2">
            <div className="text-xs text-[#64748b]">{q.label}</div>
            <div className="text-2xl font-mono font-bold">
              {q.used} <span className="text-sm text-[#64748b]">/ {q.limit}</span>
            </div>
            <div className="h-1.5 w-full rounded bg-[#0f1522] overflow-hidden">
              <div
                className="h-full bg-blue-500"
                style={{ width: `${Math.min(100, (q.used / Math.max(1, q.limit)) * 100)}%` }}
              />
            </div>
          </Card>
        ))}
      </div>

      <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-4">
        {Object.entries(data.available_plans).map(([key, info]: any) => {
          const active = data.plan === key;
          return (
            <Card key={key} className={`p-5 space-y-3 ${active ? "border-blue-500/60 bg-blue-950/15" : ""}`}>
              <div className="flex items-center justify-between">
                <h3 className="text-base font-semibold">{info.label}</h3>
                {active && <Badge tone="success">Current</Badge>}
              </div>
              <div className="text-2xl font-mono font-bold">
                ${info.monthly_price_usd}<span className="text-xs text-[#64748b] font-sans">/mo</span>
              </div>
              <ul className="text-xs text-[#94a3b8] space-y-1 font-mono">
                <li>Up to {info.max_seats} seats</li>
                <li>Up to {info.max_projects} projects</li>
                <li>{info.max_runs_per_month.toLocaleString()} runs/mo</li>
                <li>{info.max_mc_iterations.toLocaleString()} MC max iter</li>
              </ul>
              <Button
                variant={active ? "secondary" : "primary"}
                size="sm"
                className="w-full"
                disabled={active || planMut.isPending}
                onClick={() => planMut.mutate(key)}
              >
                {active ? "Selected" : "Switch Plan"}
              </Button>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
