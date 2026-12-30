"use client";

import React, { useState } from "react";
import { Bot, Send, ShieldAlert, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge, Button, Card, Input } from "@/components/ui/Primitives";

interface Message {
  role: "user" | "assistant";
  content: string;
  tool?: string;
  blocked?: boolean;
  requiresApproval?: boolean;
}

export function CopilotPanel({ projectId, runId }: { projectId: string; runId?: string | null }) {
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      content:
        "I am the tool-grounded AI Decision Copilot. I only explain persisted simulation engine outputs and never invent numerical results. Try asking: 'Explain why this scenario differs from baseline', 'Suggest scenarios for +15% price', or 'Create an executive brief'.",
      tool: "ready",
    },
  ]);

  const send = async (text?: string) => {
    const q = (text ?? prompt).trim();
    if (!q || !projectId) return;
    setMessages((m) => [...m, { role: "user", content: q }]);
    setPrompt("");
    setLoading(true);
    try {
      const res = await apiFetch(`/v1/projects/${projectId}/copilot`, {
        method: "POST",
        body: JSON.stringify({ prompt: q, run_id: runId || undefined }),
      });
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          content: res.answer,
          tool: res.tool_used || "security_guard",
          blocked: res.injection_detected,
          requiresApproval: res.requires_human_approval,
        },
      ]);
    } catch (err: any) {
      setMessages((m) => [
        ...m,
        { role: "assistant", content: err.message || "Copilot request failed.", blocked: true },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card className="p-4 flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Bot className="h-4 w-4 text-blue-400" />
          <h3 className="text-sm font-semibold">AI Decision Copilot</h3>
        </div>
        <Badge tone="success">
          <ShieldCheck className="h-3 w-3" /> Tool-grounded
        </Badge>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {[
          "Explain why this scenario differs from baseline",
          "Create an executive decision brief",
          "Suggest scenarios for +15% price",
          "Profile uploaded dataset quality",
        ].map((chip) => (
          <button
            key={chip}
            onClick={() => send(chip)}
            className="text-[11px] rounded-md border border-[#233047] bg-[#0f1522] px-2 py-1 text-[#94a3b8] hover:text-[#f1f5f9] hover:border-[#3b82f6] transition-colors cursor-pointer"
          >
            {chip}
          </button>
        ))}
      </div>

      <div className="max-h-64 overflow-y-auto space-y-2.5 pr-1">
        {messages.map((m, i) => (
          <div
            key={i}
            className={`rounded-lg p-3 text-xs leading-relaxed whitespace-pre-wrap ${
              m.role === "user"
                ? "bg-blue-600/15 border border-blue-500/25 text-blue-100 ml-6"
                : m.blocked
                ? "bg-red-950/30 border border-red-500/40 text-red-200 mr-4"
                : "bg-[#0f1522] border border-[#233047] text-[#cbd5e1] mr-4"
            }`}
          >
            <div className="flex items-center gap-2 mb-1">
              <span className="font-mono text-[10px] uppercase tracking-wider text-[#64748b]">
                {m.role === "user" ? "You" : m.tool || "Copilot"}
              </span>
              {m.blocked && (
                <Badge tone="danger">
                  <ShieldAlert className="h-3 w-3" /> Blocked
                </Badge>
              )}
              {m.requiresApproval && <Badge tone="warning">Draft — Review Required</Badge>}
            </div>
            {m.content}
          </div>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
        className="flex gap-2"
      >
        <Input
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Ask about assumptions, deltas, data quality, or draft scenarios..."
        />
        <Button type="submit" disabled={loading || !prompt.trim()} size="md">
          <Send className="h-3.5 w-3.5" />
        </Button>
      </form>
    </Card>
  );
}
