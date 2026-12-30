"use client";

import React, { useEffect, useRef } from "react";

/**
 * High-performance animated 3D holographic globe inspired by cosmic AI command centers.
 * Renders via 2D Canvas 3D projection (zero WebGL crashes, zero React 19 peer conflicts),
 * respects prefers-reduced-motion, and never blocks clicks.
 */
export function HeroGlobe3D({ size = 420 }: { size?: number }) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    ctx.scale(dpr, dpr);

    const cx = size / 2;
    const cy = size / 2;
    const R = size * 0.36;

    // Generate Fibonacci sphere points (dense luminous globe dots)
    const numPoints = 460;
    const golden = Math.PI * (3 - Math.sqrt(5));
    const points: Array<{ x: number; y: number; z: number; node: boolean }> = [];
    for (let i = 0; i < numPoints; i++) {
      const y = 1 - (i / (numPoints - 1)) * 2;
      const r = Math.sqrt(1 - y * y);
      const theta = golden * i;
      const x = Math.cos(theta) * r;
      const z = Math.sin(theta) * r;
      points.push({ x, y, z, node: i % 37 === 0 });
    }

    // Arc pairs linking decision hubs on the sphere
    const hubIndices = points.map((p, i) => (p.node ? i : -1)).filter((i) => i >= 0);

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let angleY = 0.4;
    const angleX = 0.25;
    let raf = 0;

    const project = (x: number, y: number, z: number) => {
      const cosY = Math.cos(angleY);
      const sinY = Math.sin(angleY);
      const x1 = x * cosY - z * sinY;
      const z1 = x * sinY + z * cosY;
      const cosX = Math.cos(angleX);
      const sinX = Math.sin(angleX);
      const y2 = y * cosX - z1 * sinX;
      const z2 = y * sinX + z1 * cosX;
      const persp = 3.2 / (3.2 + z2);
      return {
        px: cx + x1 * R * persp,
        py: cy + y2 * R * persp,
        z: z2,
        persp,
      };
    };

    const draw = () => {
      ctx.clearRect(0, 0, size, size);

      // Outer cosmic glow halo (magenta top-left -> violet -> cyan bottom)
      const halo = ctx.createRadialGradient(cx, cy, R * 0.55, cx, cy, R * 1.38);
      halo.addColorStop(0, "rgba(139, 92, 246, 0.28)");
      halo.addColorStop(0.52, "rgba(59, 130, 246, 0.14)");
      halo.addColorStop(0.78, "rgba(236, 72, 153, 0.12)");
      halo.addColorStop(1, "rgba(5, 5, 14, 0)");
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, cy, R * 1.38, 0, Math.PI * 2);
      ctx.fill();

      // Core sphere Fresnel gradient
      const core = ctx.createRadialGradient(cx - R * 0.35, cy - R * 0.35, R * 0.1, cx, cy, R);
      core.addColorStop(0, "rgba(236, 72, 153, 0.34)");
      core.addColorStop(0.45, "rgba(88, 28, 235, 0.36)");
      core.addColorStop(0.85, "rgba(29, 78, 216, 0.28)");
      core.addColorStop(1, "rgba(34, 211, 238, 0.52)");
      ctx.fillStyle = core;
      ctx.beginPath();
      ctx.arc(cx, cy, R, 0, Math.PI * 2);
      ctx.fill();

      // Rotating outer geodesic rings
      ctx.save();
      ctx.strokeStyle = "rgba(167, 139, 250, 0.16)";
      ctx.lineWidth = 1;
      for (const tilt of [-0.55, 0.35]) {
        ctx.beginPath();
        ctx.ellipse(cx, cy, R * 1.18, R * 0.36, tilt + Math.sin(angleY * 0.3) * 0.08, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.restore();

      // Draw arcs between front-facing decision hubs
      ctx.lineWidth = 1.1;
      for (let i = 0; i < hubIndices.length - 1; i += 2) {
        const a = points[hubIndices[i]];
        const b = points[hubIndices[(i + 1) % hubIndices.length]];
        const pa = project(a.x, a.y, a.z);
        const pb = project(b.x, b.y, b.z);
        if (pa.z < 0.35 && pb.z < 0.35) {
          const midX = (pa.px + pb.px) / 2;
          const midY = (pa.py + pb.py) / 2 - 22;
          const grad = ctx.createLinearGradient(pa.px, pa.py, pb.px, pb.py);
          grad.addColorStop(0, "rgba(244, 114, 182, 0.55)");
          grad.addColorStop(0.5, "rgba(139, 92, 246, 0.65)");
          grad.addColorStop(1, "rgba(34, 211, 238, 0.55)");
          ctx.strokeStyle = grad;
          ctx.beginPath();
          ctx.moveTo(pa.px, pa.py);
          ctx.quadraticCurveTo(midX, midY, pb.px, pb.py);
          ctx.stroke();
        }
      }

      // Draw sphere points sorted back-to-front
      const projected = points.map((p) => ({ ...project(p.x, p.y, p.z), node: p.node, origY: p.y }));
      projected.sort((a, b) => b.z - a.z);

      for (const p of projected) {
        const alpha = Math.max(0.08, Math.min(0.95, 0.55 - p.z * 0.5));
        if (p.node && p.z < 0.25) {
          ctx.fillStyle = "rgba(34, 211, 238, 0.95)";
          ctx.beginPath();
          ctx.arc(p.px, p.py, 3.2 * p.persp, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "rgba(236, 72, 153, 0.45)";
          ctx.beginPath();
          ctx.arc(p.px, p.py, 6.2 * p.persp, 0, Math.PI * 2);
          ctx.stroke();
        } else {
          // Magenta top, violet middle, cyan bottom
          const rCol = p.origY < -0.15 ? 236 : p.origY > 0.25 ? 34 : 139;
          const gCol = p.origY < -0.15 ? 72 : p.origY > 0.25 ? 211 : 92;
          const bCol = p.origY < -0.15 ? 153 : p.origY > 0.25 ? 238 : 246;
          ctx.fillStyle = `rgba(${rCol}, ${gCol}, ${bCol}, ${alpha})`;
          ctx.beginPath();
          ctx.arc(p.px, p.py, (1.5 + (p.z < 0 ? 0.8 : 0)) * p.persp, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      // Crisp luminous rim
      ctx.strokeStyle = "rgba(34, 211, 238, 0.38)";
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.arc(cx, cy, R, 0, Math.PI * 2);
      ctx.stroke();

      if (!reduced) {
        angleY += 0.0045;
        raf = requestAnimationFrame(draw);
      }
    };

    draw();
    return () => cancelAnimationFrame(raf);
  }, [size]);

  return (
    <div className="relative flex items-center justify-center pointer-events-none select-none">
      <canvas
        ref={canvasRef}
        style={{ width: size, height: size, maxWidth: "100%" }}
        className="fs-float"
        aria-label="Animated 3D Holographic Decision Simulation Globe"
      />
    </div>
  );
}
