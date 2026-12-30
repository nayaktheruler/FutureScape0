"use client";

import React from "react";

export default function ErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="min-h-[60vh] flex items-center justify-center p-6">
      <div className="max-w-md w-full rounded-xl border border-red-500/30 bg-[#151e2e] p-6 text-center space-y-3">
        <h2 className="text-base font-semibold text-[#f1f5f9]">Unable to render this view</h2>
        <p className="text-xs text-[#94a3b8]">
          {error?.message || "An unexpected error occurred while loading this page."}
        </p>
        <div className="flex justify-center gap-2 pt-2">
          <button
            onClick={() => reset()}
            className="rounded-lg bg-[#2563eb] hover:bg-[#1d4ed8] px-4 py-2 text-xs font-medium text-white cursor-pointer"
          >
            Try again
          </button>
          <a
            href="/"
            className="rounded-lg border border-[#334563] bg-[#1b2538] hover:bg-[#24324a] px-4 py-2 text-xs font-medium text-[#f1f5f9]"
          >
            Home
          </a>
        </div>
      </div>
    </div>
  );
}
