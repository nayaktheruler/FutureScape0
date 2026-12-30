"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Camera, Cpu, RefreshCw } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/format";
import { Badge, Button, Card, LoadingState } from "@/components/ui/Primitives";
import { DigitalTwin3D } from "@/components/three/DigitalTwin3D";

export default function DigitalTwinPage() {
  const qc = useQueryClient();
  const { data: twinData, isLoading } = useQuery({ queryKey: ["digital-twin"], queryFn: () => apiFetch("/v1/startup/digital-twin") });
  const { data: warnData } = useQuery({ queryKey: ["warnings"], queryFn: () => apiFetch("/v1/startup/warnings") });
  const { data: indData } = useQuery({ queryKey: ["industries"], queryFn: () => apiFetch("/v1/startup/industries") });
  const [selectedNode, setSelectedNode] = useState<any>(null);

  const snapMut = useMutation({
    mutationFn: () => apiFetch("/v1/startup/digital-twin/snapshot", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["digital-twin"] }),
  });

  const evalMut = useMutation({
    mutationFn: () => apiFetch("/v1/startup/warnings/evaluate", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["warnings"] }),
  });

  const packMut = useMutation({
    mutationFn: (pack: any) =>
      apiFetch("/v1/startup/profile", {
        method: "PUT",
        body: JSON.stringify({ industry_pack: pack.key, ...pack.defaults }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["digital-twin"] });
      qc.invalidateQueries({ queryKey: ["startup-profile"] });
    },
  });

  if (isLoading) return <LoadingState label="Initializing 3D Business Digital Twin..." />;
  const twin = twinData?.twin;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Cpu className="h-6 w-6 text-cyan-400" /> 3D Business Digital Twin &amp; Early Warnings
          </h1>
          <p className="text-sm text-[#a5b4fc]/85">
            Live orbiting representation of your company ecosystem — read-only experiments never modify real operations.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" onClick={() => evalMut.mutate()} disabled={evalMut.isPending}>
            <RefreshCw className={`h-3.5 w-3.5 ${evalMut.isPending ? "animate-spin" : ""}`} /> Scan Early Warnings
          </Button>
          <Button size="sm" onClick={() => snapMut.mutate()} disabled={snapMut.isPending}>
            <Camera className="h-3.5 w-3.5" /> Save Snapshot
          </Button>
        </div>
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-8">
          <DigitalTwin3D
            nodes={twin?.nodes || []}
            companyName={twin?.profile?.industry_pack?.toUpperCase() || "FUTURESCAPE"}
            onSelect={(n) => setSelectedNode(n)}
          />
        </div>
        <Card className="lg:col-span-4 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Twin Health</h2>
            <Badge tone="success">{twin?.completeness_score}% Complete</Badge>
          </div>
          {selectedNode ? (
            <div className="rounded-xl bg-[#0b091c]/85 border border-cyan-400/35 p-4 space-y-1 text-xs">
              <div className="text-[10px] font-mono uppercase text-cyan-300">Selected Node • {selectedNode.group}</div>
              <div className="text-base font-semibold text-white">{selectedNode.label}</div>
              <div className="text-2xl font-mono font-bold text-pink-300">
                {selectedNode.unit.includes("USD") ? formatCurrency(selectedNode.value) : `${selectedNode.value} ${selectedNode.unit}`}
              </div>
            </div>
          ) : (
            <div className="rounded-xl bg-[#0b091c]/80 border border-[#8b5cf6]/25 p-4 text-xs text-[#a5b4fc]">
              Click any orbiting 3D node to inspect its live persisted value.
            </div>
          )}
          <div className="text-xs space-y-1.5">
            <div className="text-[#7c7aa8]">Missing Fields: {twin?.missing_fields?.length ? twin.missing_fields.join(", ") : "None"}</div>
            <div className="text-[#7c7aa8]">Last Updated: {formatDate(twin?.last_updated)}</div>
            <div className="text-[#7c7aa8]">Snapshots Saved: {twinData?.snapshots?.length || 0}</div>
          </div>
        </Card>
      </div>

      {/* Early Warning Alerts */}
      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold flex items-center gap-2"><AlertTriangle className="h-4 w-4 text-amber-300" /> AI Risk Early Warnings</h2>
        {(warnData?.warnings || []).length === 0 ? (
          <div className="text-xs text-[#7c7aa8]">No open warnings. Click &ldquo;Scan Early Warnings&rdquo; to evaluate current metrics against risk thresholds.</div>
        ) : (
          <div className="grid md:grid-cols-2 gap-3">
            {warnData.warnings.map((w: any) => (
              <div key={w.id} className="rounded-xl bg-[#0b091c]/85 border border-rose-500/30 p-3.5 text-xs space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-white">{w.title}</span>
                  <Badge tone={w.severity === "critical" || w.severity === "high" ? "danger" : "warning"}>{w.severity}</Badge>
                </div>
                <p className="text-[#a5b4fc]/85">{w.explanation}</p>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* 6 Industry Simulation Packs */}
      <div>
        <h2 className="text-sm font-semibold mb-3">Industry-Specific Model Packs</h2>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {(indData?.industries || []).map((ind: any) => (
            <Card key={ind.key} className="p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold">{ind.name}</h3>
                {twin?.profile?.industry_pack === ind.key && <Badge tone="success">Active</Badge>}
              </div>
              <p className="text-xs text-[#a5b4fc]/80">{ind.focus}</p>
              <Button variant="secondary" size="sm" onClick={() => packMut.mutate(ind)} disabled={packMut.isPending}>
                Apply Pack Defaults
              </Button>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
