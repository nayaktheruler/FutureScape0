"use client";

import React, { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Phone, RefreshCw, Save, Shield } from "lucide-react";
import { apiFetch } from "@/lib/api";
import {
  clearRecaptcha,
  createPhoneRecaptcha,
  firebaseEnrollPhoneMfaComplete,
  firebaseEnrollPhoneMfaStart,
  getFirebaseAuth,
  isFirebaseConfigured,
  mapFirebaseError,
  subscribeFirebaseAuthState,
  type RecaptchaVerifier,
} from "@/lib/firebase";
import { Badge, Button, Card, Input, LoadingState, Select } from "@/components/ui/Primitives";

function statusTone(status: string): "success" | "danger" | "warning" | "neutral" {
  if (status === "Connected") return "success";
  if (status === "Failed") return "danger";
  if (status === "Disconnected") return "warning";
  return "neutral";
}

export default function SettingsPage() {
  const qc = useQueryClient();
  const { data: org, isLoading } = useQuery({ queryKey: ["org-current"], queryFn: () => apiFetch("/v1/organizations/current") });
  const { data: connData, refetch: refetchConn } = useQuery({
    queryKey: ["connections-status"],
    queryFn: () => apiFetch("/v1/health/connections"),
  });
  const { data: metricsData, refetch: refetchMetrics } = useQuery({
    queryKey: ["health-metrics"],
    queryFn: () => apiFetch("/v1/health/metrics"),
  });

  const [name, setName] = useState("");
  const [currency, setCurrency] = useState("USD");
  const [retention, setRetention] = useState(365);
  const [aiConsent, setAiConsent] = useState(false);
  const [aiRedact, setAiRedact] = useState(true);
  const [msg, setMsg] = useState<string | null>(null);
  const [connResults, setConnResults] = useState<any>(null);
  const [connErr, setConnErr] = useState<string | null>(null);
  const [mfaSecret, setMfaSecret] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [hasFirebaseUser, setHasFirebaseUser] = useState(false);
  const [smsPhone, setSmsPhone] = useState("+91");
  const [smsDisplayName, setSmsDisplayName] = useState("My phone");
  const [smsVerificationId, setSmsVerificationId] = useState<string | null>(null);
  const [smsCode, setSmsCode] = useState("");
  const [smsLoading, setSmsLoading] = useState(false);
  const [smsMsg, setSmsMsg] = useState<string | null>(null);
  const [smsErr, setSmsErr] = useState<string | null>(null);
  const smsRecaptchaRef = useRef<RecaptchaVerifier | null>(null);

  useEffect(() => {
    if (!isFirebaseConfigured()) return;
    try {
      setHasFirebaseUser(Boolean(getFirebaseAuth().currentUser));
    } catch {
      setHasFirebaseUser(false);
    }
    const unsub = subscribeFirebaseAuthState((fbUser) => {
      setHasFirebaseUser(Boolean(fbUser));
    });
    return () => {
      unsub();
      clearRecaptcha(smsRecaptchaRef.current, "recaptcha-mfa-enroll");
      smsRecaptchaRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (org) {
      setName(org.name);
      setCurrency(org.currency);
      setRetention(org.retention_days);
      setAiConsent(org.ai_external_consent);
      setAiRedact(org.ai_redact_pii);
    }
  }, [org]);

  const saveMut = useMutation({
    mutationFn: () =>
      apiFetch("/v1/organizations/current", {
        method: "PATCH",
        body: JSON.stringify({
          name,
          currency,
          retention_days: Number(retention),
          ai_external_consent: aiConsent,
          ai_redact_pii: aiRedact,
        }),
      }),
    onSuccess: () => {
      setMsg("Organization settings saved.");
      qc.invalidateQueries({ queryKey: ["org-current"] });
    },
    onError: (e: any) => setMsg(e.message),
  });

  const testConnMut = useMutation({
    mutationFn: () =>
      apiFetch("/v1/health/connections/test", {
        method: "POST",
        timeoutMs: 30000,
        body: JSON.stringify({}),
      }),
    onSuccess: (res) => {
      setConnErr(null);
      setConnResults(res);
      refetchConn();
    },
    onError: (e: any) => setConnErr(e.message),
  });

  const setupMfa = async () => {
    const res = await apiFetch("/v1/auth/mfa/setup", { method: "POST" });
    setMfaSecret(res.secret);
  };

  const enableMfa = async () => {
    try {
      await apiFetch("/v1/auth/mfa/enable", { method: "POST", body: JSON.stringify({ code: mfaCode }) });
      setMsg("TOTP MFA enabled on your account.");
      setMfaSecret(null);
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const startSmsMfaEnroll = async () => {
    if (smsLoading) return;
    setSmsLoading(true);
    setSmsErr(null);
    setSmsMsg(null);
    try {
      clearRecaptcha(smsRecaptchaRef.current, "recaptcha-mfa-enroll");
      const verifier = await createPhoneRecaptcha("recaptcha-mfa-enroll", { size: "normal" });
      smsRecaptchaRef.current = verifier;
      const vid = await firebaseEnrollPhoneMfaStart(smsPhone, verifier);
      setSmsVerificationId(vid);
      setSmsMsg("SMS verification code sent. Enter the 6-digit code to complete MFA enrollment.");
    } catch (e: any) {
      clearRecaptcha(smsRecaptchaRef.current, "recaptcha-mfa-enroll");
      smsRecaptchaRef.current = null;
      setSmsErr(mapFirebaseError(e));
    } finally {
      setSmsLoading(false);
    }
  };

  const completeSmsMfaEnroll = async () => {
    if (!smsVerificationId || smsLoading) return;
    setSmsLoading(true);
    setSmsErr(null);
    try {
      await firebaseEnrollPhoneMfaComplete(smsVerificationId, smsCode, smsDisplayName);
      clearRecaptcha(smsRecaptchaRef.current, "recaptcha-mfa-enroll");
      smsRecaptchaRef.current = null;
      setSmsVerificationId(null);
      setSmsCode("");
      setSmsMsg("Firebase SMS MFA enrolled successfully on your account.");
    } catch (e: any) {
      setSmsErr(mapFirebaseError(e));
    } finally {
      setSmsLoading(false);
    }
  };

  if (isLoading) return <LoadingState label="Loading settings..." />;

  const activeConn = connResults || connData;
  const serviceList = activeConn?.services ? Object.values(activeConn.services) : [];

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Organization & Security Settings</h1>
        <p className="text-sm text-[#94a3b8]">Manage real API/database connectivity, retention policies, AI privacy controls, and MFA.</p>
      </div>

      {/* Live System & AI Provider Connectivity Panel */}
      <Card className="p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold flex items-center gap-2">
              <Activity className="h-4 w-4 text-blue-400" /> System, Database & AI Provider Connectivity
            </h2>
            <p className="text-xs text-[#64748b]">
              Real live checks — secrets are never returned to the browser. Statuses: Connected, Failed, Disconnected.
            </p>
          </div>
          <Button size="sm" onClick={() => { testConnMut.mutate(); refetchMetrics(); }} disabled={testConnMut.isPending}>
            <RefreshCw className={`h-3.5 w-3.5 ${testConnMut.isPending ? "animate-spin" : ""}`} />
            {testConnMut.isPending ? "Testing live..." : "Test Live Connections"}
          </Button>
        </div>

        {activeConn?.summary && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge tone={statusTone(activeConn.summary.overall_status)}>
              Overall: {activeConn.summary.overall_status}
            </Badge>
            <span className="font-mono text-[#94a3b8]">
              {activeConn.summary.connected_count} Connected • {activeConn.summary.failed_count} Failed • {activeConn.summary.disconnected_count} Disconnected
            </span>
          </div>
        )}

        {connErr && (
          <div className="rounded-lg border border-red-500/30 bg-red-950/30 px-3 py-2 text-xs text-red-200">{connErr}</div>
        )}

        <div className="grid md:grid-cols-2 gap-3">
          {serviceList.map((svc: any) => (
            <div key={svc.service} className="rounded-lg border border-[#233047] bg-[#0f1522] p-3 text-xs space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-[#f1f5f9]">{svc.label}</span>
                <Badge tone={statusTone(svc.status)}>{svc.status}</Badge>
              </div>
              <div className="text-[#94a3b8] leading-snug">{svc.message}</div>
              <div className="flex items-center gap-3 font-mono text-[10px] text-[#64748b] pt-0.5">
                {svc.latency_ms !== null && svc.latency_ms !== undefined && <span>{svc.latency_ms} ms</span>}
                {svc.http_status && <span>HTTP {svc.http_status}</span>}
                {svc.key_state && <span>{svc.key_state}</span>}
              </div>
            </div>
          ))}
        </div>

        {metricsData && (
          <div className="pt-3 border-t border-[#233047] space-y-2">
            <div className="text-xs font-medium text-[#cbd5e1]">API Runtime Telemetry</div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs font-mono">
              <div className="rounded border border-[#233047] bg-[#0f1522] p-2">
                <div className="text-[10px] text-[#64748b]">Total Requests</div>
                <div className="text-sm font-semibold">{metricsData.total_requests}</div>
              </div>
              <div className="rounded border border-[#233047] bg-[#0f1522] p-2">
                <div className="text-[10px] text-[#64748b]">Error Rate (4xx/5xx)</div>
                <div className="text-sm font-semibold">{metricsData.error_rate_pct}%</div>
              </div>
              <div className="rounded border border-[#233047] bg-[#0f1522] p-2">
                <div className="text-[10px] text-[#64748b]">Latency Avg / P95</div>
                <div className="text-sm font-semibold">{metricsData.latency_ms?.avg} / {metricsData.latency_ms?.p95} ms</div>
              </div>
              <div className="rounded border border-[#233047] bg-[#0f1522] p-2">
                <div className="text-[10px] text-[#64748b]">Uptime</div>
                <div className="text-sm font-semibold">{Math.round(metricsData.uptime_seconds)} s</div>
              </div>
            </div>
          </div>
        )}
      </Card>

      <Card className="p-6 space-y-4">
        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs text-[#94a3b8] mb-1">Organization Name</label>
            <Input value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div>
            <label className="block text-xs text-[#94a3b8] mb-1">Default Currency</label>
            <Select value={currency} onChange={(e) => setCurrency(e.target.value)}>
              <option value="USD">USD</option>
              <option value="EUR">EUR</option>
              <option value="GBP">GBP</option>
              <option value="INR">INR</option>
            </Select>
          </div>
        </div>
        <div>
          <label className="block text-xs text-[#94a3b8] mb-1">Data Retention Policy (Days)</label>
          <Input type="number" min={30} max={3650} value={retention} onChange={(e) => setRetention(Number(e.target.value))} />
        </div>
        <div className="space-y-2 pt-2 border-t border-[#233047]">
          <label className="flex items-center gap-2.5 text-xs cursor-pointer">
            <input type="checkbox" checked={aiRedact} onChange={(e) => setAiRedact(e.target.checked)} />
            <span>Redact emails, phone numbers, card numbers & tax IDs before AI processing (Recommended)</span>
          </label>
          <label className="flex items-center gap-2.5 text-xs cursor-pointer">
            <input type="checkbox" checked={aiConsent} onChange={(e) => setAiConsent(e.target.checked)} />
            <span>Allow external LLM provider calls when configured (off by default — uses local tool-grounded copilot)</span>
          </label>
        </div>
        <Button onClick={() => saveMut.mutate()} disabled={saveMut.isPending}>
          <Save className="h-3.5 w-3.5" /> Save Settings
        </Button>
        {msg && <div className="text-xs font-mono text-emerald-300">{msg}</div>}
      </Card>

      <Card className="p-6 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold flex items-center gap-2"><Shield className="h-4 w-4 text-blue-400" /> Two-Factor Authentication (TOTP MFA)</h2>
          <Badge tone="neutral">Personal Security</Badge>
        </div>
        {!mfaSecret ? (
          <Button variant="secondary" size="sm" onClick={setupMfa}>Configure Authenticator App</Button>
        ) : (
          <div className="space-y-2 text-xs">
            <div className="rounded bg-[#0f1522] border border-[#233047] p-3 font-mono">
              Secret key: <strong>{mfaSecret}</strong>
            </div>
            <div className="flex gap-2">
              <Input value={mfaCode} onChange={(e) => setMfaCode(e.target.value)} placeholder="6-digit code" className="w-40" />
              <Button size="sm" onClick={enableMfa}>Verify & Enable</Button>
            </div>
          </div>
        )}
      </Card>

      <Card className="p-6 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold flex items-center gap-2"><Phone className="h-4 w-4 text-cyan-400" /> Firebase Phone MFA (SMS 2FA)</h2>
          <Badge tone={hasFirebaseUser ? "success" : "warning"}>{hasFirebaseUser ? "Firebase Active" : "Firebase Sign-in Required"}</Badge>
        </div>
        <p className="text-xs text-[#94a3b8]">
          Enroll a verified phone number as a second sign-in factor using Firebase Multi-Factor Authentication.
          Requires Phone Sign-in enabled in Firebase Console (standard SMS rates apply).
        </p>
        <div id="recaptcha-mfa-enroll" className="min-h-[1px]" />
        {!smsVerificationId ? (
          <div className="grid sm:grid-cols-3 gap-2">
            <Input value={smsPhone} onChange={(e) => setSmsPhone(e.target.value)} placeholder="+919876543210" disabled={smsLoading} />
            <Input value={smsDisplayName} onChange={(e) => setSmsDisplayName(e.target.value)} placeholder="Device label" disabled={smsLoading} />
            <Button variant="secondary" size="sm" onClick={startSmsMfaEnroll} disabled={smsLoading || !hasFirebaseUser}>
              {smsLoading ? "Sending SMS..." : "Send Enrollment SMS"}
            </Button>
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            <Input
              inputMode="numeric"
              maxLength={6}
              value={smsCode}
              onChange={(e) => setSmsCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              placeholder="6-digit SMS OTP"
              className="w-44"
              disabled={smsLoading}
            />
            <Button size="sm" onClick={completeSmsMfaEnroll} disabled={smsLoading || smsCode.length !== 6}>
              {smsLoading ? "Enrolling..." : "Verify & Enroll Phone"}
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                clearRecaptcha(smsRecaptchaRef.current, "recaptcha-mfa-enroll");
                smsRecaptchaRef.current = null;
                setSmsVerificationId(null);
                setSmsCode("");
              }}
              disabled={smsLoading}
            >
              Cancel
            </Button>
          </div>
        )}
        {smsErr && <div className="text-xs text-rose-300">{smsErr}</div>}
        {smsMsg && <div className="text-xs font-mono text-emerald-300">{smsMsg}</div>}
      </Card>
    </div>
  );
}
