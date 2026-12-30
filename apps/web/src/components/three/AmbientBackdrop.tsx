"use client";

import React from "react";

/** Subtle atmospheric violet/magenta/cyan depth glows that never block interaction. */
export function AmbientBackdrop() {
  return (
    <div
      className="fixed inset-0 -z-10 overflow-hidden pointer-events-none select-none"
      aria-hidden="true"
    >
      <div
        className="absolute -top-40 -left-32 h-[520px] w-[520px] rounded-full opacity-25 blur-[130px]"
        style={{ background: "radial-gradient(circle, #ec4899 0%, #8b5cf6 55%, transparent 75%)" }}
      />
      <div
        className="absolute top-1/3 -right-40 h-[480px] w-[480px] rounded-full opacity-20 blur-[140px]"
        style={{ background: "radial-gradient(circle, #22d3ee 0%, #3b82f6 55%, transparent 75%)" }}
      />
      <div
        className="absolute -bottom-32 left-1/3 h-[420px] w-[420px] rounded-full opacity-20 blur-[130px]"
        style={{ background: "radial-gradient(circle, #7c3aed 0%, #4f46e5 55%, transparent 75%)" }}
      />
    </div>
  );
}
