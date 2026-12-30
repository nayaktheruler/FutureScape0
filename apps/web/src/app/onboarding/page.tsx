"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, Card, Input, Select } from "@/components/ui/Primitives";

export default function OnboardingPage() {
  const { refreshSession } = useAuth();
  const router = useRouter();
  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("SME Commerce & Subscriptions");
  const [companySize, setCompanySize] = useState("11-50");
  const [currency, setCurrency] = useState("USD");
  const [horizon, setHorizon] = useState(12);
  const [inviteToken, setInviteToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const createOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await apiFetch("/v1/organizations", {
        method: "POST",
        body: JSON.stringify({ name, industry, company_size: companySize, currency, default_horizon_months: Number(horizon) }),
      });
      await refreshSession();
      router.push("/overview");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const acceptInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await apiFetch("/v1/organizations/invitations/accept", {
        method: "POST",
        body: JSON.stringify({ token: inviteToken }),
      });
      await refreshSession();
      router.push("/overview");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0b0f17] flex items-center justify-center p-4">
      <div className="w-full max-w-2xl grid md:grid-cols-2 gap-6">
        <Card className="p-6 space-y-4">
          <h1 className="text-lg font-semibold">Create Organization</h1>
          <form onSubmit={createOrg} className="space-y-3">
            <div>
              <label className="text-xs text-[#94a3b8]">Organization Name</label>
              <Input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Acme Strategy Inc" />
            </div>
            <div>
              <label className="text-xs text-[#94a3b8]">Industry</label>
              <Input value={industry} onChange={(e) => setIndustry(e.target.value)} />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-xs text-[#94a3b8]">Size</label>
                <Select value={companySize} onChange={(e) => setCompanySize(e.target.value)}>
                  <option value="1-10">1–10</option>
                  <option value="11-50">11–50</option>
                  <option value="51-250">51–250</option>
                  <option value="250+">250+</option>
                </Select>
              </div>
              <div>
                <label className="text-xs text-[#94a3b8]">Currency</label>
                <Select value={currency} onChange={(e) => setCurrency(e.target.value)}>
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                  <option value="GBP">GBP</option>
                  <option value="INR">INR</option>
                </Select>
              </div>
            </div>
            <div>
              <label className="text-xs text-[#94a3b8]">Default Planning Horizon (Months)</label>
              <Input type="number" min={1} max={60} value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} />
            </div>
            <Button type="submit" className="w-full" disabled={loading}>Create Workspace</Button>
          </form>
        </Card>

        <Card className="p-6 space-y-4">
          <h2 className="text-lg font-semibold">Join via Invitation</h2>
          <p className="text-xs text-[#94a3b8]">Paste an invite token issued by your organization owner or admin.</p>
          <form onSubmit={acceptInvite} className="space-y-3">
            <Input required value={inviteToken} onChange={(e) => setInviteToken(e.target.value)} placeholder="inv_..." />
            <Button type="submit" variant="secondary" className="w-full" disabled={loading}>Accept Invitation</Button>
          </form>
          {error && <div className="rounded-lg border border-red-500/30 bg-red-950/30 px-3 py-2 text-xs text-red-200">{error}</div>}
        </Card>
      </div>
    </div>
  );
}
