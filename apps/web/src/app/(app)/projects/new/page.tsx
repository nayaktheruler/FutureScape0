"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { Button, Card, Input, Select, Textarea } from "@/components/ui/Primitives";

export default function NewProjectPage() {
  const router = useRouter();
  const { data: tplData } = useQuery({
    queryKey: ["model-templates"],
    queryFn: () => apiFetch("/v1/model-templates"),
  });

  const [name, setName] = useState("");
  const [statement, setStatement] = useState("");
  const [businessUnit, setBusinessUnit] = useState("Commercial & Revenue");
  const [horizon, setHorizon] = useState(12);
  const [riskTolerance, setRiskTolerance] = useState("moderate");
  const [templateKey, setTemplateKey] = useState("sme_pricing_growth");
  const [deadline, setDeadline] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const p = await apiFetch("/v1/projects", {
        method: "POST",
        body: JSON.stringify({
          name,
          decision_statement: statement,
          business_unit: businessUnit,
          planning_horizon_months: Number(horizon),
          risk_tolerance: riskTolerance,
          template_key: templateKey,
          decision_deadline: deadline || undefined,
        }),
      });
      router.push(`/projects/${p.id}`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Create Decision Project</h1>
        <p className="text-sm text-[#94a3b8]">Define the business decision clearly and initialize a typed simulation model template.</p>
      </div>

      <Card className="p-6">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-[#cbd5e1] mb-1">Project Name</label>
            <Input required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Q2 15% Price Increase Evaluation" />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#cbd5e1] mb-1">Decision Statement (plain language)</label>
            <Textarea
              rows={3}
              required
              value={statement}
              onChange={(e) => setStatement(e.target.value)}
              placeholder="What happens to cumulative net profit, customer count, and cash runway if we raise unit price by 15% and shift marketing spend?"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#cbd5e1] mb-1">Model Template</label>
            <Select value={templateKey} onChange={(e) => setTemplateKey(e.target.value)}>
              {(tplData?.templates || [{ template_key: "sme_pricing_growth", name: "SME Pricing, Revenue & Growth Model" }]).map((t: any) => (
                <option key={t.template_key} value={t.template_key}>
                  {t.name} {t.is_primary ? "(Primary Beachhead)" : ""}
                </option>
              ))}
            </Select>
          </div>
          <div className="grid sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-[#cbd5e1] mb-1">Horizon (Months)</label>
              <Input type="number" min={1} max={60} value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#cbd5e1] mb-1">Risk Tolerance</label>
              <Select value={riskTolerance} onChange={(e) => setRiskTolerance(e.target.value)}>
                <option value="low">Low</option>
                <option value="moderate">Moderate</option>
                <option value="high">High</option>
              </Select>
            </div>
            <div>
              <label className="block text-xs font-medium text-[#cbd5e1] mb-1">Decision Deadline</label>
              <Input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-[#cbd5e1] mb-1">Business Unit</label>
            <Input value={businessUnit} onChange={(e) => setBusinessUnit(e.target.value)} />
          </div>

          {error && <div className="rounded-lg border border-red-500/30 bg-red-950/30 px-3 py-2 text-xs text-red-200">{error}</div>}
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => router.back()}>Cancel</Button>
            <Button type="submit" disabled={loading}>{loading ? "Initializing..." : "Create Project & Draft Model"}</Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
