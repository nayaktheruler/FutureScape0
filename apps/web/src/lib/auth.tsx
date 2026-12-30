"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch, getStoredOrgId, getStoredToken, setStoredOrgId, setStoredToken } from "@/lib/api";
import { firebaseSignOut } from "@/lib/firebase";

export interface Membership {
  organization_id: string;
  organization_name: string;
  slug: string;
  role: string;
  currency: string;
  is_demo: boolean;
  industry: string;
}

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  email_verified: boolean;
  mfa_enabled?: boolean;
}

interface AuthContextValue {
  user: AuthUser | null;
  memberships: Membership[];
  activeOrg: Membership | null;
  loading: boolean;
  refreshSession: () => Promise<void>;
  setSession: (token: string, user: AuthUser, memberships: Membership[]) => void;
  switchOrg: (orgId: string) => void;
  logout: () => Promise<void>;
  startDemoSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [activeOrgId, setActiveOrgId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshSession = useCallback(async () => {
    const tok = getStoredToken();
    if (!tok) {
      setUser(null);
      setMemberships([]);
      setActiveOrgId(null);
      setLoading(false);
      return;
    }
    try {
      const data = await apiFetch<{ user: AuthUser; memberships: Membership[] }>("/v1/auth/me");
      setUser(data.user);
      setMemberships(data.memberships);
      const saved = getStoredOrgId();
      const matched = data.memberships.find((m) => m.organization_id === saved) || data.memberships[0] || null;
      const nextOrgId = matched ? matched.organization_id : null;
      setActiveOrgId(nextOrgId);
      setStoredOrgId(nextOrgId);
    } catch (err: any) {
      // Only clear stored session when the server explicitly rejects the token (401).
      // Preserve token across transient network/timeout errors on refresh.
      if (err?.status === 401) {
        setStoredToken(null);
        setStoredOrgId(null);
        setUser(null);
        setMemberships([]);
        setActiveOrgId(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshSession();
  }, [refreshSession]);

  const setSession = useCallback((token: string, nextUser: AuthUser, nextMemberships: Membership[]) => {
    setStoredToken(token);
    setUser(nextUser);
    setMemberships(nextMemberships);
    const firstOrg = nextMemberships[0]?.organization_id || null;
    setActiveOrgId(firstOrg);
    setStoredOrgId(firstOrg);
  }, []);

  const switchOrg = useCallback((orgId: string) => {
    setActiveOrgId(orgId);
    setStoredOrgId(orgId);
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiFetch("/v1/auth/logout", { method: "POST" });
    } catch {
      // ignore if already expired
    }
    await firebaseSignOut();
    setStoredToken(null);
    setStoredOrgId(null);
    setUser(null);
    setMemberships([]);
    setActiveOrgId(null);
  }, []);

  const startDemoSession = useCallback(async () => {
    const res = await apiFetch<{ access_token: string; user: AuthUser; memberships: Membership[] }>(
      "/v1/auth/demo-session",
      { method: "POST" }
    );
    setSession(res.access_token, res.user, res.memberships);
  }, [setSession]);

  const activeOrg = memberships.find((m) => m.organization_id === activeOrgId) || memberships[0] || null;

  return (
    <AuthContext.Provider
      value={{ user, memberships, activeOrg, loading, refreshSession, setSession, switchOrg, logout, startDemoSession }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
