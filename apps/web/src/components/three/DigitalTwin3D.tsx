"use client";

import React, { useEffect, useRef } from "react";

interface TwinNode {
  id: string;
  label: string;
  value: number;
  unit: string;
  group: string;
}

const GROUP_COLORS: Record<string, string> = {
  finance: "#ec4899",
  growth: "#22d3ee",
  ops: "#a855f7",
};

/**
 * Interactive 3D orbiting Business Digital Twin visualization driven by real persisted metrics.
 */
export function DigitalTwin3D({
  nodes,
  companyName = "Business Twin",
  onSelect,
}: {
  nodes: TwinNode[];
  companyName?: string;
  onSelect?: (node: TwinNode) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const hitRefs = useRef<Array<{ x: number; y: number; r: number; node: TwinNode }>>([]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const width = 680;
    const height = 380;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    ctx.scale(dpr, dpr);

    const cx = width / 2;
    const cy = height / 2;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let t = 0;
    let raf = 0;

    const draw = () => {
      ctx.clearRect(0, 0, width, height);

      // Floor isometric grid aura
      ctx.save();
      ctx.strokeStyle = "rgba(139, 92, 246, 0.14)";
      ctx.lineWidth = 1;
      for (const rx of [120, 200, 275]) {
        ctx.beginPath();
        ctx.ellipse(cx, cy, rx, rx * 0.42, 0, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.restore();

      // Central core pulse
      const pulse = 36 + Math.sin(t * 2.2) * 3;
      const coreGlow = ctx.createRadialGradient(cx, cy, 4, cx, cy, pulse * 1.9);
      coreGlow.addColorStop(0, "rgba(236, 72, 153, 0.7)");
      coreGlow.addColorStop(0.5, "rgba(139, 92, 246, 0.35)");
      coreGlow.addColorStop(1, "rgba(34, 211, 238, 0)");
      ctx.fillStyle = coreGlow;
      ctx.beginPath();
      ctx.arc(cx, cy, pulse * 1.9, 0, Math.PI * 2);
      ctx.fill();

      const coreGrad = ctx.createLinearGradient(cx - 26, cy - 26, cx + 26, cy + 26);
      coreGrad.addColorStop(0, "#ec4899");
      coreGrad.addColorStop(0.5, "#8b5cf6");
      coreGrad.addColorStop(1, "#22d3ee");
      ctx.fillStyle = coreGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, 26, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = "#ffffff";
      ctx.font = "600 10px ui-monospace, monospace";
      ctx.textAlign = "center";
      ctx.fillText("TWIN", cx, cy + 4);

      hitRefs.current = [];
      const count = Math.max(1, nodes.length);
      const positions = nodes.map((node, i) => {
        const ang = (i / count) * Math.PI * 2 + t * 0.28;
        const orbitX = 225;
        const orbitY = 98;
        const x = cx + Math.cos(ang) * orbitX;
        const y = cy + Math.sin(ang) * orbitY;
        const depth = Math.sin(ang); // -1 back, +1 front
        return { node, x, y, depth };
      });
      positions.sort((a, b) => a.depth - b.depth);

      // Connecting glowing beams
      for (const p of positions) {
        const col = GROUP_COLORS[p.node.group] || "#8b5cf6";
        ctx.strokeStyle = col + "66";
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(p.x, p.y);
        ctx.stroke();

        // Flowing signal pulse along beam
        const frac = (t * 0.4 + p.x * 0.002) % 1;
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.arc(cx + (p.x - cx) * frac, cy + (p.y - cy) * frac, 2.2, 0, Math.PI * 2);
        ctx.fill();
      }

      // Draw orbiting metric nodes
      for (const p of positions) {
        const col = GROUP_COLORS[p.node.group] || "#8b5cf6";
        const scale = 0.88 + (p.depth + 1) * 0.12;
        const rad = 18 * scale;
        ctx.fillStyle = "rgba(18, 15, 43, 0.92)";
        ctx.strokeStyle = col;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(p.x, p.y, rad, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = "#f5f3ff";
        ctx.font = `600 ${Math.round(11 * scale)}px system-ui, sans-serif`;
        ctx.textAlign = "center";
        ctx.fillText(p.node.label, p.x, p.y - rad - 8);

        ctx.fillStyle = col;
        ctx.font = `600 ${Math.round(10 * scale)}px ui-monospace, monospace`;
        const valTxt =
          p.node.value >= 1000
            ? `${(p.node.value / 1000).toFixed(1)}k`
            : `${Math.round(p.node.value)}`;
        ctx.fillText(valTxt, p.x, p.y + 4);

        hitRefs.current.push({ x: p.x, y: p.y, r: rad + 8, node: p.node });
      }

      ctx.fillStyle = "rgba(165,180,252,0.55)";
      ctx.font = "11px ui-monospace, monospace";
      ctx.textAlign = "left";
      ctx.fillText(`${companyName} — Interactive 3D Ecosystem`, 14, 22);

      if (!reduced) {
        t += 0.012;
        raf = requestAnimationFrame(draw);
      }
    };

    draw();
    return () => cancelAnimationFrame(raf);
  }, [nodes, companyName]);

  const handleClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!onSelect || !canvasRef.current) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * 680;
    const y = ((e.clientY - rect.top) / rect.height) * 380;
    for (const h of hitRefs.current) {
      if (Math.hypot(x - h.x, y - h.y) <= h.r) {
        onSelect(h.node);
        break;
      }
    }
  };

  return (
    <div className="w-full overflow-hidden rounded-2xl border border-[#8b5cf6]/30 bg-[#08061a]/90 p-2">
      <canvas
        ref={canvasRef}
        onClick={handleClick}
        className="w-full h-auto cursor-pointer block"
        style={{ aspectRatio: "680 / 380" }}
      />
    </div>
  );
}
