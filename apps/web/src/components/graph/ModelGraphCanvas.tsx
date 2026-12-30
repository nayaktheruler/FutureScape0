"use client";

import React, { useMemo } from "react";
import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";

const KIND_STYLES: Record<string, { border: string; bg: string; label: string; badge: string }> = {
  input: { border: "#475569", bg: "#111827", label: "INPUT", badge: "#94a3b8" },
  parameter: { border: "#2563eb", bg: "#111c33", label: "PARAM", badge: "#60a5fa" },
  variable: { border: "#d97706", bg: "#1c1917", label: "CALC", badge: "#fbbf24" },
  output: { border: "#059669", bg: "#0f231d", label: "OUTPUT", badge: "#34d399" },
};

export function ModelGraphCanvas({
  variables,
  edges,
  selectedKey,
  onSelectVariable,
}: {
  variables: any[];
  edges: any[];
  selectedKey?: string | null;
  onSelectVariable: (key: string) => void;
}) {
  const nodes: Node[] = useMemo(
    () =>
      (variables || []).map((v) => {
        const st = KIND_STYLES[v.kind] || KIND_STYLES.parameter;
        const isSel = selectedKey === v.variable_key;
        return {
          id: v.variable_key,
          position: { x: Number(v.position_x || 0), y: Number(v.position_y || 0) },
          data: {
            label: (
              <div className="text-left min-w-[175px]">
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span
                    className="text-[9px] font-mono font-bold tracking-wider"
                    style={{ color: st.badge }}
                  >
                    {st.label}
                  </span>
                  <span className="text-[10px] font-mono text-[#64748b]">{v.unit}</span>
                </div>
                <div className="text-xs font-semibold text-[#f1f5f9] leading-tight">{v.name}</div>
                <div className="mt-1 flex items-center justify-between text-[11px] font-mono text-[#94a3b8]">
                  <span>{v.default_value !== null && v.default_value !== undefined ? v.default_value : "fx()"}</span>
                  {v.confidence === "low" && <span className="text-amber-400 text-[9px]">LOW CONF</span>}
                </div>
              </div>
            ),
          },
          style: {
            background: st.bg,
            border: `1.5px solid ${isSel ? "#60a5fa" : st.border}`,
            boxShadow: isSel ? "0 0 0 2px rgba(59,130,246,0.35)" : "none",
            borderRadius: 10,
            padding: "8px 10px",
            cursor: "pointer",
          },
        };
      }),
    [variables, selectedKey]
  );

  const flowEdges: Edge[] = useMemo(
    () =>
      (edges || []).map((e, i) => ({
        id: e.id || `e-${i}`,
        source: e.source_key,
        target: e.target_key,
        label: e.label || undefined,
        animated: false,
        style: { stroke: "#334155", strokeWidth: 1.5 },
        labelStyle: { fill: "#64748b", fontSize: 10 },
        markerEnd: { type: MarkerType.ArrowClosed, color: "#475569", width: 14, height: 14 },
      })),
    [edges]
  );

  return (
    <div className="h-[520px] w-full rounded-xl border border-[#233047] bg-[#0b0f17] overflow-hidden">
      <ReactFlow
        nodes={nodes}
        edges={flowEdges}
        onNodeClick={(_e, node) => onSelectVariable(node.id)}
        fitView
        fitViewOptions={{ padding: 0.16 }}
        minZoom={0.35}
        maxZoom={1.6}
      >
        <Background color="#1e293b" gap={20} />
        <Controls />
      </ReactFlow>
    </div>
  );
}
