"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { firebaseSignInGoogle, firebaseSignUpEmail, isFirebaseConfigured, mapFirebaseError } from "@/lib/firebase";
import { Button, Card, Input, Select } from "@/components/ui/Primitives";
import { AmbientBackdrop } from "@/components/three/AmbientBackdrop";
import { ThemeToggle } from "@/components/ThemeToggle";

export default function SignupPage() {
  const { setSession } = useAuth();
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [orgName, setOrgName] = useState("");
  const [currency, setCurrency] = useState("USD");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const exchangeFirebase = async (idToken: string, name: string, organizationName?: string) => {
    const res = await apiFetch("/v1/auth/firebase", {
      method: "POST",
      body: JSON.stringify({
        id_token: idToken,
        full_name: name,
        organization_name: organizationName || undefined,
        currency,
      }),
    });
    setSession(res.access_token, res.user, res.memberships);
    if (res.memberships.length > 0) router.push("/overview");
    else router.push("/onboarding");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);

    const cleanName = fullName.trim();
    const cleanEmail = email.trim().toLowerCase();
    const cleanOrg = orgName.trim();

    if (cleanName.length < 2) {
      setError("Full name must be at least 2 characters.");
      return;
    }
    if (password.length < 8 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
      setError("Password must be at least 8 characters and include both letters and numbers.");
      return;
    }

    setLoading(true);
    try {
      if (isFirebaseConfigured()) {
        const { idToken } = await firebaseSignUpEmail(cleanEmail, password, cleanName);
        setInfo("Verification email sent. Completing workspace setup...");
        await exchangeFirebase(idToken, cleanName, cleanOrg);
        return;
      }

      const res = await apiFetch("/v1/auth/signup", {
        method: "POST",
        body: JSON.stringify({
          full_name: cleanName,
          email: cleanEmail,
          password,
          organization_name: cleanOrg || undefined,
          currency,
        }),
      });
      setSession(res.access_token, res.user, res.memberships);
      if (res.memberships.length > 0) router.push("/overview");
      else router.push("/onboarding");
    } catch (err: any) {
      setError(err?.code?.startsWith?.("auth/") ? mapFirebaseError(err) : err.message || "Could not create account.");
    } finally {
      setLoading(false);
    }
  };

  const handleGoogle = async () => {
    setLoading(true);
    setError(null);
    try {
      const { user, idToken } = await firebaseSignInGoogle();
      await exchangeFirebase(idToken, user.displayName || "New User", orgName.trim() || undefined);
    } catch (err: any) {
      setError(mapFirebaseError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen relative flex items-center justify-center p-4">
      <AmbientBackdrop />
      <div className="fixed top-4 right-4 z-40">
        <ThemeToggle />
      </div>

      <div className="w-full max-w-md space-y-5">
        <div className="text-center space-y-2">
          <Link href="/" className="inline-flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl fs-gradient-btn flex items-center justify-center font-mono text-sm font-bold text-white">
              FS
            </div>
            <span className="text-xl font-bold tracking-tight">Futurescape</span>
          </Link>
          <p className="text-sm text-[#a5b4fc]">Create your isolated workspace with Firebase Auth</p>
        </div>

        <Card className="p-6 space-y-4">
          <form onSubmit={handleSubmit} className="space-y-3.5">
            <div>
              <label className="block text-xs font-medium text-[#c4b5fd] mb-1">Full Name</label>
              <Input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Alex Morgan" />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#c4b5fd] mb-1">Work Email</label>
              <Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="alex@acme.com" />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#c4b5fd] mb-1">Password (8+ chars, letters &amp; numbers)</label>
              <Input type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" />
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div className="col-span-2">
                <label className="block text-xs font-medium text-[#c4b5fd] mb-1">Organization Name</label>
                <Input value={orgName} onChange={(e) => setOrgName(e.target.value)} placeholder="Acme Goods Ltd" />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#c4b5fd] mb-1">Currency</label>
                <Select value={currency} onChange={(e) => setCurrency(e.target.value)}>
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                  <option value="GBP">GBP</option>
                  <option value="INR">INR</option>
                  <option value="SGD">SGD</option>
                </Select>
              </div>
            </div>
            {error && <div className="rounded-xl border border-rose-500/35 bg-rose-950/25 px-3 py-2 text-xs text-rose-200">{error}</div>}
            {info && <div className="rounded-xl border border-emerald-400/35 bg-emerald-950/20 px-3 py-2 text-xs text-emerald-200">{info}</div>}
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Creating workspace..." : "Create account & workspace"}
            </Button>
          </form>

          <div className="relative py-1">
            <div className="border-t border-[#8b5cf6]/25" />
            <span className="absolute left-1/2 -translate-x-1/2 -top-2 px-2 text-[11px] text-[#7c7aa8] bg-[#120f2b]">or</span>
          </div>

          <Button variant="secondary" className="w-full" onClick={handleGoogle} disabled={loading}>
            Sign up with Google
          </Button>
        </Card>

        <p className="text-center text-xs text-[#a5b4fc]">
          Already have an account?{" "}
          <Link href="/login" className="text-pink-400 hover:underline font-medium">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
