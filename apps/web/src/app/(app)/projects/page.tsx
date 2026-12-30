"use client";

import React from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, FolderKanban, Plus, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState } from "@/components/ui/Primitives";

export default function ProjectsPage() {
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["projects"],
    queryFn: () => apiFetch("/v1/projects"),
  });

  const delMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/projects/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });

  if (isLoading) return <LoadingState label="Loading decision projects..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const projects = data.projects || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Decision Projects</h1>
          <p className="text-sm text-[#94a3b8]">Each project captures a real business decision, data versions, models, scenarios, and approvals.</p>
        </div>
        <Link href="/projects/new">
          <Button size="sm">
            <Plus className="h-4 w-4" /> New Decision Project
          </Button>
        </Link>
      </div>

      {projects.length === 0 ? (
        <EmptyState
          icon={<FolderKanban className="h-6 w-6" />}
          title="No decision projects yet"
          description="Create your first pricing, revenue, cost, or growth simulation project using an explicit validated template."
          action={
            <Link href="/projects/new">
              <Button>Create First Project</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {projects.map((p: any) => (
            <Card key={p.id} className="p-5 flex flex-col justify-between gap-4">
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <h2 className="text-base font-semibold">{p.name}</h2>
                    {p.is_synthetic_demo && <Badge tone="warning">Synthetic Demo</Badge>}
                  </div>
                  <Badge tone={p.status === "approved" ? "success" : "accent"}>{p.status}</Badge>
                </div>
                <p className="text-xs text-[#94a3b8] line-clamp-2">{p.decision_statement || p.description || "No decision statement specified yet."}</p>
                <div className="flex flex-wrap gap-3 text-[11px] font-mono text-[#64748b] pt-1">
                  <span>{p.planning_horizon_months} mo horizon</span>
                  <span>{p.currency}</span>
                  <span>{p.counts.datasets} datasets</span>
                  <span>{p.counts.scenarios} scenarios</span>
                  <span>{p.counts.runs} runs</span>
                </div>
              </div>
              <div className="flex items-center justify-between pt-3 border-t border-[#233047]">
                <span className="text-[11px] text-[#64748b]">Updated {formatDate(p.updated_at)}</span>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => {
                      if (confirm(`Delete project "${p.name}"?`)) delMut.mutate(p.id);
                    }}
                    className="p-1.5 rounded-md text-[#64748b] hover:text-red-300 hover:bg-red-500/10 cursor-pointer"
                    title="Delete project"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                  <Link href={`/projects/${p.id}`}>
                    <Button variant="secondary" size="sm">
                      Open <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  </Link>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
