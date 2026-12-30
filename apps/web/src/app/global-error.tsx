"use client";

import React from "react";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en">
      <body
        style={{
          backgroundColor: "#0b0f17",
          color: "#f1f5f9",
          fontFamily: "system-ui, -apple-system, sans-serif",
          minHeight: "100vh",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          padding: "24px",
        }}
      >
        <div
          style={{
            maxWidth: "460px",
            width: "100%",
            backgroundColor: "#151e2e",
            border: "1px solid #233047",
            borderRadius: "12px",
            padding: "24px",
            textAlign: "center",
          }}
        >
          <h2 style={{ fontSize: "18px", fontWeight: 600, marginBottom: "8px" }}>
            Something went wrong
          </h2>
          <p style={{ fontSize: "13px", color: "#94a3b8", marginBottom: "16px" }}>
            {error?.message || "An unexpected client error occurred."}
          </p>
          <button
            onClick={() => reset()}
            style={{
              backgroundColor: "#2563eb",
              color: "#fff",
              border: "none",
              borderRadius: "8px",
              padding: "8px 18px",
              fontSize: "13px",
              fontWeight: 500,
              cursor: "pointer",
            }}
          >
            Reload Workspace
          </button>
        </div>
      </body>
    </html>
  );
}
