"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Blocks } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge, Button, Card, LoadingState } from "@/components/ui/Primitives";

export default function ModelsPage() {
  const { data: tplData, isLoading: l1 } = useQuery({ queryKey: ["model-templates"], queryFn: () => apiFetch("/v1/model-templates") });
  const { data: modData, isLoading: l2 } = useQuery({ queryKey: ["models-all"], queryFn: () => apiFetch("/v1/models") });

  if (l1 || l2) return <LoadingState label="Loading model library..." />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Model Library</h1>
        <p className="text-sm text-[#94a3b8]">Typed, versioned simulation model templates and your active workspace models.</p>
      </div>

      <div>
        <h2 className="text-sm font-semibold mb-3">Validated Templates</h2>
        <div className="grid md:grid-cols-3 gap-4">
          {(tplData?.templates || []).map((t: any) => (
            <Card key={t.template_key} className="p-5 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <Blocks className="h-5 w-5 text-blue-400" />
                {t.is_primary ? <Badge tone="success">Primary Beachhead</Badge> : <Badge tone="neutral">Vertical Pack</Badge>}
              </div>
              <div>
                <h3 className="text-sm font-semibold">{t.name}</h3>
                <p className="text-xs text-[#94a3b8] mt-1">{t.description}</p>
              </div>
              <div className="text-[11px] font-mono text-[#64748b]">{t.variable_count} typed variables & formulas</div>
            </Card>
          ))}
        </div>
      </div>

      <div>
        <h2 className="text-sm font-semibold mb-3">Workspace Models</h2>
        <div className="grid md:grid-cols-2 gap-4">
          {(modData?.models || []).map((m: any) => (
            <Card key={m.id} className="p-5 flex items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-semibold">{m.name}</h3>
                  <Badge tone={m.active_version?.assumptions_approved ? "success" : "warning"}>
                    v{m.active_version?.version_number} • {m.active_version?.status}
                  </Badge>
                </div>
                <p className="text-xs text-[#64748b] mt-1">
                  {m.variables?.length || 0} variables • {m.edges?.length || 0} causal edges • Engine v{m.active_version?.engine_version}
                </p>
              </div>
              <Link href={`/studio?project=${m.project_id}`}>
                <Button variant="secondary" size="sm">Open <ArrowRight className="h-3.5 w-3.5" /></Button>
              </Link>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
