"use client";

import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Brain, CheckCircle2, Send, ShieldCheck, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatCurrency } from "@/lib/format";
import { Badge, Button, Card, Input, LoadingState } from "@/components/ui/Primitives";

export default function CoFounderPage() {
  const { data: profData, isLoading } = useQuery({
    queryKey: ["startup-profile"],
    queryFn: () => apiFetch("/v1/startup/profile"),
  });
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState<Array<{ q: string; res: any }>>([]);

  const askMut = useMutation({
    mutationFn: (q: string) =>
      apiFetch("/v1/startup/cofounder", {
        method: "POST",
        body: JSON.stringify({ question: q }),
      }),
    onSuccess: (res, q) => {
      setHistory((prev) => [{ q, res }, ...prev]);
      setQuestion("");
    },
  });

  if (isLoading) return <LoadingState label="Loading AI Startup Co-Founder..." />;
  const p = profData?.profile;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Brain className="h-6 w-6 text-pink-400" /> AI Startup Co-Founder
          </h1>
          <p className="text-sm text-[#a5b4fc]/85">
            Autonomous Scenario Agent grounded strictly in your real Business Profile, Monte Carlo runs, and risk alerts.
          </p>
        </div>
        <Badge tone={p?.is_synthetic ? "warning" : "success"}>
          <ShieldCheck className="h-3 w-3" /> {p?.is_synthetic ? "Synthetic Demo Context" : "Live Org Data"}
        </Badge>
      </div>

      {/* Live Company Context Bar */}
      {p && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {[
            { label: "Available Capital", val: formatCurrency(p.available_capital), color: "text-cyan-300" },
            { label: "Monthly Revenue", val: formatCurrency(p.monthly_revenue), color: "text-emerald-300" },
            { label: "Monthly Burn", val: formatCurrency(p.monthly_burn), color: "text-pink-300" },
            { label: "Static Runway", val: p.static_runway_months >= 999 ? "Cash Positive" : `${p.static_runway_months} mo`, color: "text-purple-300" },
          ].map((k) => (
            <Card key={k.label} className="p-4">
              <div className="text-[11px] uppercase tracking-wider text-[#7c7aa8]">{k.label}</div>
              <div className={`text-xl font-mono font-bold mt-1 ${k.color}`}>{k.val}</div>
            </Card>
          ))}
        </div>
      )}

      {/* Ask Panel */}
      <Card className="p-5 space-y-4">
        <div className="flex flex-wrap gap-2">
          {[
            "How risky is our cash runway over the next 18 months?",
            "Should we cut spending by 20% or push marketing?",
            "Are we ready to hire 2 engineers safely?",
            "What is our biggest operational risk right now?",
          ].map((chip) => (
            <button
              key={chip}
              onClick={() => askMut.mutate(chip)}
              className="text-xs rounded-full border border-[#8b5cf6]/30 bg-[#1a153c]/70 px-3 py-1.5 text-[#c4b5fd] hover:text-white hover:border-pink-400/50 transition-colors cursor-pointer"
            >
              <Sparkles className="h-3 w-3 inline mr-1 text-pink-300" />
              {chip}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (question.trim()) askMut.mutate(question.trim());
          }}
          className="flex gap-2"
        >
          <Input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask your AI Co-Founder a strategic business decision question..."
          />
          <Button type="submit" disabled={askMut.isPending || !question.trim()}>
            <Send className="h-4 w-4" /> {askMut.isPending ? "Simulating..." : "Analyze"}
          </Button>
        </form>
      </Card>

      {/* Agent Responses */}
      <div className="space-y-4">
        {history.map((item, idx) => (
          <Card key={idx} className="p-5 space-y-4 border-violet-400/35">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="text-sm font-semibold text-white">&ldquo;{item.q}&rdquo;</div>
              <Badge tone={item.res.injection_detected ? "danger" : "warning"}>
                {item.res.injection_detected ? "Blocked" : "Requires Human Approval"}
              </Badge>
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2">
              {(item.res.agent_steps || []).map((st: any, i: number) => (
                <div key={i} className="rounded-lg bg-[#0b091c]/80 border border-[#8b5cf6]/25 px-3 py-2 text-[11px] font-mono text-[#c4b5fd] flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-cyan-400 shrink-0" />
                  <span className="truncate">{st.step}</span>
                </div>
              ))}
            </div>
            <div className="rounded-xl bg-[#09071a]/85 border border-[#8b5cf6]/20 p-4 text-sm text-[#e9d5ff] whitespace-pre-wrap leading-relaxed">
              {item.res.answer}
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
