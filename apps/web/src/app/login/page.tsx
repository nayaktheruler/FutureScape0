"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertTriangle, ArrowRight, KeyRound, Mail, Phone, RefreshCw, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  clearRecaptcha,
  createPhoneRecaptcha,
  firebaseGetMfaResolver,
  firebaseResolvePhoneMfaSignIn,
  firebaseSendPhoneMfaChallenge,
  firebaseSendPhoneOtp,
  firebaseSendResetEmail,
  firebaseSignInEmail,
  firebaseSignInGoogle,
  getFirebaseErrorCode,
  getFirebaseProjectId,
  getMissingFirebaseConfigKeys,
  isFirebaseConfigured,
  isValidE164Phone,
  mapFirebaseError,
  normalizeE164Phone,
  type ConfirmationResult,
  type MultiFactorResolver,
  type RecaptchaVerifier,
} from "@/lib/firebase";
import { Button, Card, Input } from "@/components/ui/Primitives";
import { AmbientBackdrop } from "@/components/three/AmbientBackdrop";
import { ThemeToggle } from "@/components/ThemeToggle";

const RECAPTCHA_PHONE_ID = "recaptcha-phone-login";
const RECAPTCHA_MFA_ID = "recaptcha-mfa-login";
const RESEND_COOLDOWN_SEC = 60;

export default function LoginPage() {
  const { setSession, startDemoSession } = useAuth();
  const router = useRouter();
  const [mode, setMode] = useState<"email" | "phone" | "reset">("email");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [needsMfa, setNeedsMfa] = useState(false);

  // Firebase Phone MFA challenge state (when an email user has SMS 2FA enrolled)
  const [mfaResolver, setMfaResolver] = useState<MultiFactorResolver | null>(null);
  const [mfaHintIndex, setMfaHintIndex] = useState(0);
  const [mfaVerificationId, setMfaVerificationId] = useState<string | null>(null);
  const [mfaOtp, setMfaOtp] = useState("");

  // Phone OTP state
  const [phone, setPhone] = useState("+91");
  const [otp, setOtp] = useState("");
  const [confirmObj, setConfirmObj] = useState<ConfirmationResult | null>(null);
  const [resendCooldown, setResendCooldown] = useState(0);
  const [captchaSolved, setCaptchaSolved] = useState(false);
  const [providerDisabledError, setProviderDisabledError] = useState(false);

  const recaptchaRef = useRef<RecaptchaVerifier | null>(null);
  const mfaRecaptchaRef = useRef<RecaptchaVerifier | null>(null);
  const sendingRef = useRef(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const missingFirebaseKeys = getMissingFirebaseConfigKeys();
  const firebaseReady = missingFirebaseKeys.length === 0;
  const projectId = getFirebaseProjectId();

  const destroyPhoneRecaptcha = useCallback(() => {
    clearRecaptcha(recaptchaRef.current, RECAPTCHA_PHONE_ID);
    recaptchaRef.current = null;
    setCaptchaSolved(false);
  }, []);

  const destroyMfaRecaptcha = useCallback(() => {
    clearRecaptcha(mfaRecaptchaRef.current, RECAPTCHA_MFA_ID);
    mfaRecaptchaRef.current = null;
  }, []);

  // Cleanup reCAPTCHA verifiers on unmount
  useEffect(() => {
    return () => {
      destroyPhoneRecaptcha();
      destroyMfaRecaptcha();
    };
  }, [destroyPhoneRecaptcha, destroyMfaRecaptcha]);

  // Cooldown countdown timer for Resend OTP
  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = window.setInterval(() => {
      setResendCooldown((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [resendCooldown]);

  const switchMode = (next: "email" | "phone" | "reset") => {
    if (mode === next) return;
    destroyPhoneRecaptcha();
    destroyMfaRecaptcha();
    setMode(next);
    setError(null);
    setInfo(null);
    setProviderDisabledError(false);
    if (next !== "email") {
      setMfaResolver(null);
      setMfaVerificationId(null);
      setMfaOtp("");
    }
  };

  const exchangeFirebaseToken = async (idToken: string, fullName?: string) => {
    const res = await apiFetch("/v1/auth/firebase", {
      method: "POST",
      body: JSON.stringify({ id_token: idToken, full_name: fullName }),
    });
    setSession(res.access_token, res.user, res.memberships);
    if (res.memberships.length === 0) router.push("/onboarding");
    else router.push("/overview");
  };

  const handleEmailLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    setLoading(true);
    setError(null);
    setInfo(null);
    setProviderDisabledError(false);
    const cleanEmail = email.trim().toLowerCase();

    try {
      // Pre-existing local-only accounts (e.g. demo@futurescape.local) verify via backend scrypt auth
      if (cleanEmail.endsWith(".local") || !isFirebaseConfigured()) {
        const res = await apiFetch("/v1/auth/login", {
          method: "POST",
          body: JSON.stringify({ email: cleanEmail, password, totp_code: totp.trim() || undefined }),
        });
        setSession(res.access_token, res.user, res.memberships);
        if (res.memberships.length === 0) router.push("/onboarding");
        else router.push("/overview");
        return;
      }

      try {
        const { user, idToken } = await firebaseSignInEmail(cleanEmail, password);
        await exchangeFirebaseToken(idToken, user.displayName || undefined);
      } catch (fbErr: any) {
        const code = getFirebaseErrorCode(fbErr);
        if (code === "auth/multi-factor-auth-required") {
          const resolver = firebaseGetMfaResolver(fbErr);
          setMfaResolver(resolver);
          setMfaHintIndex(0);
          setMfaVerificationId(null);
          setMfaOtp("");
          setInfo("Two-factor SMS verification is enabled on this account. Send a code to finish signing in.");
          return;
        }
        // Fallback strictly for previously registered local SQLite accounts
        if (code === "auth/invalid-credential" || code === "auth/user-not-found") {
          const res = await apiFetch("/v1/auth/login", {
            method: "POST",
            body: JSON.stringify({ email: cleanEmail, password, totp_code: totp.trim() || undefined }),
          });
          setSession(res.access_token, res.user, res.memberships);
          if (res.memberships.length === 0) router.push("/onboarding");
          else router.push("/overview");
          return;
        }
        throw new Error(mapFirebaseError(fbErr));
      }
    } catch (err: any) {
      if (err.code === "MFA_REQUIRED") setNeedsMfa(true);
      setError(err.message || "Sign in failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleSendMfaChallenge = async () => {
    if (!mfaResolver || loading) return;
    const hint = mfaResolver.hints[mfaHintIndex];
    if (!hint) {
      setError("No SMS second factor found on this account.");
      return;
    }
    setLoading(true);
    setError(null);
    setInfo(null);
    setProviderDisabledError(false);
    try {
      destroyMfaRecaptcha();
      const verifier = await createPhoneRecaptcha(RECAPTCHA_MFA_ID, {
        size: "normal",
        onExpired: () => setError("reCAPTCHA expired. Please complete it again."),
      });
      mfaRecaptchaRef.current = verifier;
      const vid = await firebaseSendPhoneMfaChallenge(hint, mfaResolver.session, verifier);
      setMfaVerificationId(vid);
      setInfo(`SMS verification code sent to ${(hint as any).phoneNumber || "your enrolled phone"}.`);
    } catch (err: any) {
      const code = getFirebaseErrorCode(err);
      if (code === "auth/operation-not-allowed") setProviderDisabledError(true);
      destroyMfaRecaptcha();
      setError(mapFirebaseError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyMfaChallenge = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!mfaResolver || !mfaVerificationId || loading) return;
    const cleanCode = mfaOtp.replace(/\D/g, "").slice(0, 6);
    if (cleanCode.length !== 6) {
      setError("Enter the 6-digit SMS verification code.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const { user, idToken } = await firebaseResolvePhoneMfaSignIn(mfaResolver, mfaVerificationId, cleanCode);
      destroyMfaRecaptcha();
      setMfaResolver(null);
      setMfaVerificationId(null);
      setMfaOtp("");
      await exchangeFirebaseToken(idToken, user.displayName || undefined);
    } catch (err: any) {
      const code = getFirebaseErrorCode(err);
      if (code === "auth/code-expired" || code === "auth/session-expired") {
        setMfaVerificationId(null);
        setMfaOtp("");
        destroyMfaRecaptcha();
      }
      setError(mapFirebaseError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleGoogle = async () => {
    if (loading) return;
    setLoading(true);
    setError(null);
    setInfo(null);
    setProviderDisabledError(false);
    try {
      const { user, idToken } = await firebaseSignInGoogle();
      await exchangeFirebaseToken(idToken, user.displayName || undefined);
    } catch (err: any) {
      setError(mapFirebaseError(err));
    } finally {
      setLoading(false);
    }
  };

  const requestPhoneOtp = async () => {
    if (loading || sendingRef.current) return;
    setError(null);
    setInfo(null);
    setProviderDisabledError(false);

    if (!firebaseReady) {
      setError(`Firebase configuration incomplete. Missing: ${missingFirebaseKeys.join(", ")}`);
      return;
    }

    const normalized = normalizeE164Phone(phone);
    if (!isValidE164Phone(normalized)) {
      setError("Enter a valid phone number in international E.164 format including country code (e.g. +919876543210).");
      return;
    }

    sendingRef.current = true;
    setLoading(true);
    setPhone(normalized);

    try {
      // Always reset prior verifier because reCAPTCHA tokens are strictly one-time use.
      destroyPhoneRecaptcha();
      const verifier = await createPhoneRecaptcha(RECAPTCHA_PHONE_ID, {
        size: "normal",
        onSolved: () => {
          setCaptchaSolved(true);
          setError(null);
        },
        onExpired: () => {
          setCaptchaSolved(false);
          setError("reCAPTCHA expired. Please complete it again and resend OTP.");
        },
      });
      recaptchaRef.current = verifier;

      const res = await firebaseSendPhoneOtp(normalized, verifier);
      setConfirmObj(res);
      setOtp("");
      setResendCooldown(RESEND_COOLDOWN_SEC);
      setInfo(`6-digit SMS OTP accepted by Firebase and sent to ${normalized}. Enter the code below.`);
    } catch (err: any) {
      const code = getFirebaseErrorCode(err);
      if (code === "auth/operation-not-allowed") {
        setProviderDisabledError(true);
      }
      // Clear expired/consumed verifier so retrying renders cleanly
      destroyPhoneRecaptcha();
      setError(mapFirebaseError(err));
    } finally {
      sendingRef.current = false;
      setLoading(false);
    }
  };

  const handleSendOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    await requestPhoneOtp();
  };

  const handleChangePhone = () => {
    destroyPhoneRecaptcha();
    setConfirmObj(null);
    setOtp("");
    setResendCooldown(0);
    setError(null);
    setInfo(null);
    setProviderDisabledError(false);
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!confirmObj || loading) return;
    const cleanOtp = otp.replace(/\D/g, "").slice(0, 6);
    if (cleanOtp.length !== 6) {
      setError("Enter the complete 6-digit numeric OTP code.");
      return;
    }

    setLoading(true);
    setError(null);
    setInfo(null);
    try {
      const cred = await confirmObj.confirm(cleanOtp);
      const idToken = await cred.user.getIdToken(true);
      destroyPhoneRecaptcha();
      await exchangeFirebaseToken(idToken, cred.user.phoneNumber || undefined);
    } catch (err: any) {
      const code = getFirebaseErrorCode(err);
      if (code === "auth/code-expired" || code === "auth/session-expired") {
        // Expired confirmation cannot be reused — clear state and force fresh OTP request
        setConfirmObj(null);
        setOtp("");
        setResendCooldown(0);
        destroyPhoneRecaptcha();
      }
      setError(mapFirebaseError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    setLoading(true);
    setError(null);
    setInfo(null);
    setProviderDisabledError(false);
    try {
      await firebaseSendResetEmail(email);
      setInfo("Password reset email sent via Firebase. Check your inbox.");
    } catch (err: any) {
      setError(mapFirebaseError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleDemo = async () => {
    if (loading) return;
    setLoading(true);
    setError(null);
    try {
      await startDemoSession();
      router.push("/overview");
    } catch (err: any) {
      setError(err.message || "Could not start demo session.");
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
          <p className="text-sm text-[#a5b4fc]">Sign in with Firebase Auth (Email, Google, or Phone OTP)</p>
        </div>

        <Card className="p-6 space-y-4">
          <div className="grid grid-cols-3 gap-1.5 text-xs">
            <Button size="sm" variant={mode === "email" ? "primary" : "secondary"} onClick={() => switchMode("email")} disabled={loading}>
              <Mail className="h-3.5 w-3.5" /> Email
            </Button>
            <Button size="sm" variant={mode === "phone" ? "primary" : "secondary"} onClick={() => switchMode("phone")} disabled={loading}>
              <Phone className="h-3.5 w-3.5" /> Phone OTP
            </Button>
            <Button size="sm" variant={mode === "reset" ? "primary" : "secondary"} onClick={() => switchMode("reset")} disabled={loading}>
              <KeyRound className="h-3.5 w-3.5" /> Reset
            </Button>
          </div>

          {!firebaseReady && (
            <div className="rounded-xl border border-amber-400/35 bg-amber-950/20 px-3 py-2 text-xs text-amber-200">
              Firebase client config missing: {missingFirebaseKeys.join(", ")}. Local accounts and Synthetic Demo remain available.
            </div>
          )}

          {mode === "email" && !mfaResolver && (
            <form onSubmit={handleEmailLogin} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-[#c4b5fd] mb-1">Work Email</label>
                <Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#c4b5fd] mb-1">Password</label>
                <Input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" />
              </div>
              {needsMfa && (
                <div>
                  <label className="block text-xs font-medium text-[#c4b5fd] mb-1">MFA Authenticator Code</label>
                  <Input
                    inputMode="numeric"
                    maxLength={6}
                    value={totp}
                    onChange={(e) => setTotp(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    placeholder="123456"
                  />
                </div>
              )}
              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? "Signing in..." : "Sign in"}
              </Button>
            </form>
          )}

          {mode === "email" && mfaResolver && (
            <div className="space-y-3">
              <div className="flex items-center gap-2 text-xs font-medium text-[#c4b5fd]">
                <ShieldCheck className="h-4 w-4 text-cyan-400" />
                Firebase SMS Two-Factor Verification
              </div>
              {mfaResolver.hints.length > 1 && (
                <div className="space-y-1">
                  <label className="block text-[11px] text-[#a5b4fc]">Choose second factor</label>
                  <select
                    className="w-full rounded-xl border border-[#8b5cf6]/30 bg-[#0d1024] px-3 py-2 text-xs"
                    value={mfaHintIndex}
                    onChange={(e) => setMfaHintIndex(Number(e.target.value))}
                    disabled={loading}
                  >
                    {mfaResolver.hints.map((h, idx) => (
                      <option key={h.uid} value={idx}>
                        {h.displayName || (h as any).phoneNumber || `Phone factor ${idx + 1}`}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div id={RECAPTCHA_MFA_ID} className="flex justify-center min-h-[1px]" />

              {!mfaVerificationId ? (
                <div className="space-y-2">
                  <p className="text-[11px] text-[#94a3b8]">
                    You will receive an SMS verification code on{" "}
                    {(mfaResolver.hints[mfaHintIndex] as any)?.phoneNumber || "your enrolled phone"}. Standard SMS rates apply.
                  </p>
                  <Button type="button" className="w-full" onClick={handleSendMfaChallenge} disabled={loading}>
                    {loading ? "Sending MFA code..." : "Send SMS Verification Code"}
                  </Button>
                </div>
              ) : (
                <form onSubmit={handleVerifyMfaChallenge} className="space-y-3">
                  <div>
                    <label className="block text-xs font-medium text-[#c4b5fd] mb-1">6-digit SMS Code</label>
                    <Input
                      required
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      maxLength={6}
                      value={mfaOtp}
                      onChange={(e) => setMfaOtp(e.target.value.replace(/\D/g, "").slice(0, 6))}
                      placeholder="123456"
                    />
                  </div>
                  <Button type="submit" className="w-full" disabled={loading || mfaOtp.length !== 6}>
                    {loading ? "Verifying..." : "Verify & Complete Sign in"}
                  </Button>
                </form>
              )}

              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="w-full text-xs"
                onClick={() => {
                  destroyMfaRecaptcha();
                  setMfaResolver(null);
                  setMfaVerificationId(null);
                  setMfaOtp("");
                  setError(null);
                  setInfo(null);
                }}
                disabled={loading}
              >
                Cancel MFA &amp; return to email login
              </Button>
            </div>
          )}

          {mode === "phone" && (
            <div className="space-y-3">
              {!confirmObj ? (
                <form onSubmit={handleSendOtp} className="space-y-3">
                  <div>
                    <label className="block text-xs font-medium text-[#c4b5fd] mb-1">Phone Number (E.164 format)</label>
                    <Input
                      required
                      type="tel"
                      autoComplete="tel"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="+919876543210"
                      disabled={loading}
                    />
                    <p className="mt-1 text-[11px] text-[#94a3b8]">
                      Include country code (e.g. +91 for India, +1 for US). Standard SMS rates may apply.
                    </p>
                  </div>
                  <div id={RECAPTCHA_PHONE_ID} className="flex justify-center min-h-[1px]" />
                  {captchaSolved && (
                    <p className="text-[11px] text-emerald-300 text-center">reCAPTCHA verified — sending SMS request...</p>
                  )}
                  <Button type="submit" className="w-full" disabled={loading || !firebaseReady}>
                    {loading ? (
                      <>
                        <RefreshCw className="h-3.5 w-3.5 animate-spin" /> Sending OTP...
                      </>
                    ) : (
                      "Send 6-digit SMS OTP"
                    )}
                  </Button>
                </form>
              ) : (
                <form onSubmit={handleVerifyOtp} className="space-y-3">
                  <div className="flex items-center justify-between text-[11px] text-[#a5b4fc]">
                    <span>Code sent to <strong className="font-mono text-white">{phone}</strong></span>
                    <button
                      type="button"
                      className="text-pink-400 hover:underline disabled:opacity-50"
                      onClick={handleChangePhone}
                      disabled={loading}
                    >
                      Change phone number
                    </button>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#c4b5fd] mb-1">Enter 6-digit OTP Code</label>
                    <Input
                      required
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      maxLength={6}
                      value={otp}
                      onChange={(e) => setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))}
                      placeholder="123456"
                      disabled={loading}
                    />
                  </div>
                  <div id={RECAPTCHA_PHONE_ID} className="flex justify-center min-h-[1px]" />
                  <Button type="submit" className="w-full" disabled={loading || otp.length !== 6}>
                    {loading ? (
                      <>
                        <RefreshCw className="h-3.5 w-3.5 animate-spin" /> Verifying OTP...
                      </>
                    ) : (
                      "Verify OTP & Sign in"
                    )}
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    className="w-full text-xs"
                    disabled={loading || resendCooldown > 0}
                    onClick={requestPhoneOtp}
                  >
                    {resendCooldown > 0 ? `Resend OTP in ${resendCooldown}s` : "Resend OTP"}
                  </Button>
                </form>
              )}
            </div>
          )}

          {mode === "reset" && (
            <form onSubmit={handleReset} className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-[#c4b5fd] mb-1">Account Email</label>
                <Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" />
              </div>
              <Button type="submit" className="w-full" disabled={loading || !firebaseReady}>
                {loading ? "Sending reset email..." : "Send Password Reset Link"}
              </Button>
            </form>
          )}

          {error && (
            <div className="rounded-xl border border-rose-500/35 bg-rose-950/25 px-3 py-2 text-xs text-rose-200 space-y-1.5">
              <div>{error}</div>
              {providerDisabledError && (
                <div className="flex items-start gap-1.5 pt-1 border-t border-rose-500/20 text-[11px] text-amber-200">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                  <span>
                    Action required in Firebase Console ({projectId || "your project"}): go to{" "}
                    <strong>Authentication → Sign-in method → Phone → Enable</strong>. For local testing without SMS billing,
                    add fictional numbers under <strong>Phone numbers for testing</strong> and verify{" "}
                    <strong>localhost</strong> is listed under <strong>Authentication → Settings → Authorized domains</strong>.
                  </span>
                </div>
              )}
            </div>
          )}
          {info && <div className="rounded-xl border border-emerald-400/35 bg-emerald-950/20 px-3 py-2 text-xs text-emerald-200">{info}</div>}

          <div className="relative py-1">
            <div className="border-t border-[#8b5cf6]/25" />
            <span className="absolute left-1/2 -translate-x-1/2 -top-2 px-2 text-[11px] text-[#7c7aa8] bg-[#120f2b]">or</span>
          </div>

          <Button variant="secondary" className="w-full" onClick={handleGoogle} disabled={loading || !firebaseReady}>
            Continue with Google
          </Button>
          <Button variant="ghost" className="w-full text-xs" onClick={handleDemo} disabled={loading}>
            Launch Synthetic Demo Workspace <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </Card>

        <p className="text-center text-xs text-[#a5b4fc]">
          New to Futurescape?{" "}
          <Link href="/signup" className="text-pink-400 hover:underline font-medium">
            Create an organization
          </Link>
        </p>
      </div>
    </div>
  );
}
