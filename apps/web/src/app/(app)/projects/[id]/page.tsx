"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, BarChart3, CheckCircle2, MessageSquare, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/format";
import { Badge, Button, Card, ErrorState, Input, LoadingState, Select, Textarea } from "@/components/ui/Primitives";
import { CopilotPanel } from "@/components/copilot/CopilotPanel";

export default function ProjectDetailPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [comment, setComment] = useState("");
  const [decision, setDecision] = useState("approved");
  const [rationale, setRationale] = useState("");
  const [actMonth, setActMonth] = useState(1);
  const [actRev, setActRev] = useState("");
  const [actProf, setActProf] = useState("");
  const [actCust, setActCust] = useState("");
  const [feedbackErr, setFeedbackErr] = useState<string | null>(null);

  const { data: project, isLoading, error } = useQuery({
    queryKey: ["project", id],
    queryFn: () => apiFetch(`/v1/projects/${id}`),
  });
  const { data: commentsData } = useQuery({
    queryKey: ["comments", id],
    queryFn: () => apiFetch(`/v1/projects/${id}/comments`),
  });
  const { data: approvalsData } = useQuery({
    queryKey: ["approvals", id],
    queryFn: () => apiFetch(`/v1/projects/${id}/approvals`),
  });
  const { data: actualsData } = useQuery({
    queryKey: ["actuals", id],
    queryFn: () => apiFetch(`/v1/projects/${id}/actuals`),
  });

  const commentMut = useMutation({
    mutationFn: () => apiFetch(`/v1/projects/${id}/comments`, { method: "POST", body: JSON.stringify({ body: comment }) }),
    onSuccess: () => {
      setComment("");
      setFeedbackErr(null);
      qc.invalidateQueries({ queryKey: ["comments", id] });
    },
    onError: (e: any) => setFeedbackErr(e.message),
  });

  const approvalMut = useMutation({
    mutationFn: () => apiFetch(`/v1/projects/${id}/approvals`, { method: "POST", body: JSON.stringify({ decision, rationale }) }),
    onSuccess: () => {
      setRationale("");
      setFeedbackErr(null);
      qc.invalidateQueries({ queryKey: ["approvals", id] });
      qc.invalidateQueries({ queryKey: ["project", id] });
    },
    onError: (e: any) => setFeedbackErr(e.message),
  });

  const actualMut = useMutation({
    mutationFn: () =>
      apiFetch(`/v1/projects/${id}/actuals`, {
        method: "POST",
        body: JSON.stringify({
          month_index: Number(actMonth),
          actual_revenue: Number(actRev),
          actual_net_profit: Number(actProf),
          actual_customers: Number(actCust),
        }),
      }),
    onSuccess: () => {
      setActRev("");
      setActProf("");
      setActCust("");
      qc.invalidateQueries({ queryKey: ["actuals", id] });
    },
    onError: (e: any) => setFeedbackErr(e.message),
  });

  if (isLoading) return <LoadingState label="Loading decision project..." />;
  if (error || !project) return <ErrorState message={(error as Error)?.message || "Project not found."} />;

  const cal = actualsData?.calibration;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-2xl font-bold tracking-tight">{project.name}</h1>
            <Badge tone={project.status === "approved" ? "success" : "accent"}>{project.status}</Badge>
            {project.is_synthetic_demo && <Badge tone="warning">Synthetic Demo</Badge>}
          </div>
          <p className="text-sm text-[#94a3b8] max-w-3xl">{project.decision_statement || project.description}</p>
        </div>
        <div className="flex gap-2">
          <Link href={`/studio?project=${id}`}>
            <Button variant="secondary" size="sm"><Activity className="h-4 w-4" /> Control Room</Button>
          </Link>
          <Link href={`/comparison?project=${id}`}>
            <Button size="sm"><BarChart3 className="h-4 w-4" /> Future Comparison</Button>
          </Link>
        </div>
      </div>

      {feedbackErr && (
        <div className="rounded-lg border border-red-500/30 bg-red-950/30 px-4 py-2 text-xs text-red-200">{feedbackErr}</div>
      )}

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {/* Forecast vs Actual Calibration */}
          <Card className="p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold">Forecast vs Actual Tracking & Drift Calibration</h2>
                <p className="text-xs text-[#64748b]">Compare real reported monthly outcomes against the baseline simulation.</p>
              </div>
              {cal?.drift_status && (
                <Badge tone={cal.drift_status === "on_track" ? "success" : cal.drift_status === "watch" ? "warning" : "danger"}>
                  {cal.drift_status.replace("_", " ")}
                </Badge>
              )}
            </div>
            {cal?.rows?.length > 0 ? (
              <>
                <div className="grid grid-cols-3 gap-3 text-xs">
                  <div className="rounded-lg bg-[#0f1522] border border-[#233047] p-3">
                    <div className="text-[#64748b]">Revenue MAPE</div>
                    <div className="text-lg font-mono font-semibold">{cal.revenue_mape_pct}%</div>
                  </div>
                  <div className="rounded-lg bg-[#0f1522] border border-[#233047] p-3">
                    <div className="text-[#64748b]">Customer MAPE</div>
                    <div className="text-lg font-mono font-semibold">{cal.customer_mape_pct}%</div>
                  </div>
                  <div className="rounded-lg bg-[#0f1522] border border-[#233047] p-3">
                    <div className="text-[#64748b]">Profit Bias</div>
                    <div className="text-lg font-mono font-semibold">{formatCurrency(cal.profit_bias, project.currency)}</div>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="text-left text-[#64748b] border-b border-[#233047]">
                        <th className="py-2 pr-3">Month</th>
                        <th className="py-2 pr-3">Sim Revenue</th>
                        <th className="py-2 pr-3">Actual Revenue</th>
                        <th className="py-2 pr-3">Variance</th>
                        <th className="py-2 pr-3">Sim Profit</th>
                        <th className="py-2">Actual Profit</th>
                      </tr>
                    </thead>
                    <tbody>
                      {cal.rows.map((r: any) => (
                        <tr key={r.month} className="border-b border-[#233047]/60 font-mono">
                          <td className="py-2 pr-3 font-sans">{r.label}</td>
                          <td className="py-2 pr-3">{formatCurrency(r.simulated_revenue, project.currency)}</td>
                          <td className="py-2 pr-3">{formatCurrency(r.actual_revenue, project.currency)}</td>
                          <td className={`py-2 pr-3 ${Math.abs(r.revenue_variance_pct) > 10 ? "text-amber-400" : "text-emerald-400"}`}>
                            {r.revenue_variance_pct > 0 ? "+" : ""}{r.revenue_variance_pct}%
                          </td>
                          <td className="py-2 pr-3">{formatCurrency(r.simulated_profit, project.currency)}</td>
                          <td className="py-2">{formatCurrency(r.actual_profit, project.currency)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <ul className="space-y-1 text-xs text-[#94a3b8] list-disc pl-5">
                  {(cal.recommendations || []).map((rec: string, i: number) => <li key={i}>{rec}</li>)}
                </ul>
              </>
            ) : (
              <div className="text-xs text-[#64748b] py-4">No actual monthly performance recorded yet.</div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                actualMut.mutate();
              }}
              className="grid sm:grid-cols-5 gap-2 pt-3 border-t border-[#233047]"
            >
              <Input type="number" min={1} max={60} value={actMonth} onChange={(e) => setActMonth(Number(e.target.value))} placeholder="Month #" />
              <Input required type="number" step="any" value={actRev} onChange={(e) => setActRev(e.target.value)} placeholder="Actual Rev" />
              <Input required type="number" step="any" value={actProf} onChange={(e) => setActProf(e.target.value)} placeholder="Actual Profit" />
              <Input required type="number" step="any" value={actCust} onChange={(e) => setActCust(e.target.value)} placeholder="Customers" />
              <Button type="submit" variant="secondary" size="sm">Record Actual</Button>
            </form>
          </Card>

          {/* Comments & Collaboration */}
          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold flex items-center gap-2"><MessageSquare className="h-4 w-4 text-blue-400" /> Stakeholder Comments</h2>
            <div className="space-y-2.5">
              {(commentsData?.comments || []).map((c: any) => (
                <div key={c.id} className="rounded-lg bg-[#0f1522] border border-[#233047] p-3 text-xs">
                  <div className="flex justify-between text-[#64748b] mb-1">
                    <span className="font-medium text-[#cbd5e1]">{c.author_name}</span>
                    <span>{formatDate(c.created_at)}</span>
                  </div>
                  <p className="text-[#cbd5e1]">{c.body}</p>
                </div>
              ))}
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (comment.trim()) commentMut.mutate();
              }}
              className="flex gap-2"
            >
              <Input value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Add review note or @mention..." />
              <Button type="submit" size="sm" disabled={!comment.trim()}>Post</Button>
            </form>
          </Card>
        </div>

        {/* Right Column: Copilot + Immutable Approvals */}
        <div className="space-y-6">
          <CopilotPanel projectId={id} />

          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-emerald-400" /> Immutable Approvals</h2>
            <div className="space-y-2">
              {(approvalsData?.approvals || []).map((a: any) => (
                <div key={a.id} className="rounded-lg bg-[#0f1522] border border-[#233047] p-3 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <Badge tone={a.decision === "approved" ? "success" : "warning"}>{a.decision}</Badge>
                    <span className="text-[#64748b]">{formatDate(a.decided_at)}</span>
                  </div>
                  <div className="text-[#cbd5e1]">{a.rationale || "No rationale provided."}</div>
                  <div className="text-[#64748b]">{a.decided_by_name}</div>
                </div>
              ))}
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                approvalMut.mutate();
              }}
              className="space-y-2 pt-3 border-t border-[#233047]"
            >
              <Select value={decision} onChange={(e) => setDecision(e.target.value)}>
                <option value="approved">Approve Decision</option>
                <option value="requested_changes">Request Changes</option>
                <option value="rejected">Reject</option>
              </Select>
              <Textarea rows={2} value={rationale} onChange={(e) => setRationale(e.target.value)} placeholder="Document decision rationale..." />
              <Button type="submit" size="sm" className="w-full">
                <CheckCircle2 className="h-3.5 w-3.5" /> Record Immutable Approval
              </Button>
            </form>
          </Card>
        </div>
      </div>
    </div>
  );
}
