"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { checkBackendHealth } from "@/lib/api";
import {
  Activity,
  BarChart3,
  Blocks,
  Brain,
  Compass,
  Cpu,
  CreditCard,
  Database,
  FileText,
  Flame,
  FolderKanban,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Plug,
  Settings,
  ShieldCheck,
  TrendingUp,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { cn, ROLE_LABELS } from "@/lib/format";
import { Badge, LoadingState } from "@/components/ui/Primitives";
import { AmbientBackdrop } from "@/components/three/AmbientBackdrop";
import { ThemeToggle } from "@/components/ThemeToggle";

const NAV_ITEMS = [
  { href: "/overview", label: "Overview", icon: LayoutDashboard },
  { href: "/cofounder", label: "AI Co-Founder", icon: Brain },
  { href: "/viability", label: "Business Viability", icon: ShieldCheck },
  { href: "/stocks", label: "Stock Intelligence", icon: TrendingUp },
  { href: "/survival", label: "Survival & Runway", icon: Flame },
  { href: "/digital-twin", label: "3D Digital Twin", icon: Cpu },
  { href: "/intelligence", label: "Market & Decisions", icon: Compass },
  { href: "/projects", label: "Decision Projects", icon: FolderKanban },
  { href: "/studio", label: "Simulation Studio", icon: Activity },
  { href: "/comparison", label: "Future Comparison", icon: BarChart3 },
  { href: "/scenarios", label: "Scenario Library", icon: GitBranch },
  { href: "/data-sources", label: "Data Sources", icon: Database },
  { href: "/models", label: "Model Library", icon: Blocks },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/integrations", label: "Integrations", icon: Plug },
  { href: "/team", label: "Team & Access", icon: Users },
  { href: "/audit", label: "Audit & Governance", icon: ShieldCheck },
  { href: "/billing", label: "Billing & Usage", icon: CreditCard },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, activeOrg, memberships, switchOrg, logout, loading } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState<"Connecting" | "Connected" | "Database unavailable" | "Temporarily unavailable">("Connecting");

  const pollHealth = React.useCallback(async () => {
    const res = await checkBackendHealth();
    setApiStatus(res.status);
  }, []);

  useEffect(() => {
    pollHealth();
    const id = setInterval(pollHealth, 30000);
    return () => clearInterval(id);
  }, [pollHealth]);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    } else if (!loading && user && memberships.length === 0 && pathname !== "/onboarding") {
      router.replace("/onboarding");
    }
  }, [loading, user, memberships.length, pathname, router]);

  if (loading) {
    return (
      <div className="min-h-screen bg-[#0b0f17] flex items-center justify-center">
        <LoadingState label="Restoring Futurescape workspace..." />
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-[#0b0f17] flex items-center justify-center">
        <LoadingState label="Redirecting to sign in..." />
      </div>
    );
  }

  if (memberships.length === 0) {
    return (
      <div className="min-h-screen bg-[#0b0f17] flex items-center justify-center">
        <LoadingState label="Redirecting to workspace setup..." />
      </div>
    );
  }

  return (
    <div className="min-h-screen relative text-[#f5f3ff] flex">
      <AmbientBackdrop />
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "hidden md:flex flex-col border-r border-[#8b5cf6]/20 bg-[#09071a]/85 backdrop-blur-xl transition-all duration-150 shrink-0",
          collapsed ? "w-16" : "w-60"
        )}
      >
        <div className="h-14 flex items-center justify-between px-4 border-b border-[#8b5cf6]/20">
          <Link href="/overview" className="flex items-center gap-2.5 overflow-hidden">
            <div className="h-8 w-8 rounded-xl fs-gradient-btn flex items-center justify-center shrink-0 font-mono text-xs font-bold text-white">
              FS
            </div>
            {!collapsed && <span className="font-bold tracking-tight text-sm whitespace-nowrap">Futurescape</span>}
          </Link>
          <button
            onClick={() => setCollapsed((v) => !v)}
            className="text-[#64748b] hover:text-[#cbd5e1] p-1 rounded cursor-pointer"
            aria-label="Toggle sidebar"
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-2 space-y-0.5">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href || (item.href !== "/overview" && pathname.startsWith(item.href + "/"));
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                title={collapsed ? item.label : undefined}
                className={cn(
                  "flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-sm transition-all",
                  active
                    ? "bg-gradient-to-r from-pink-500/20 via-violet-500/20 to-cyan-500/10 text-white font-medium border border-violet-400/35 shadow-[0_0_16px_-6px_rgba(139,92,246,0.6)]"
                    : "text-[#a5b4fc]/80 hover:text-white hover:bg-[#1a153c]/70 border border-transparent"
                )}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-[#233047] p-3">
          {!collapsed && (
            <div className="mb-2 px-1">
              <div className="text-xs font-medium text-[#f1f5f9] truncate">{user.full_name}</div>
              <div className="text-[11px] text-[#64748b] truncate">{user.email}</div>
            </div>
          )}
          <button
            onClick={async () => {
              await logout();
              router.push("/");
            }}
            className="w-full flex items-center justify-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[#94a3b8] hover:text-red-300 hover:bg-red-500/10 transition-colors cursor-pointer"
          >
            <LogOut className="h-3.5 w-3.5" />
            {!collapsed && "Sign out"}
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex">
          <div className="fixed inset-0 bg-black/70" onClick={() => setMobileOpen(false)} />
          <aside className="relative w-64 max-w-[80vw] bg-[#0e1420] border-r border-[#233047] flex flex-col">
            <div className="h-14 flex items-center justify-between px-4 border-b border-[#233047]">
              <span className="font-semibold text-sm">Futurescape</span>
              <button onClick={() => setMobileOpen(false)} aria-label="Close navigation">
                <X className="h-5 w-5 text-[#94a3b8]" />
              </button>
            </div>
            <nav className="flex-1 overflow-y-auto p-2 space-y-0.5">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={cn(
                      "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm",
                      active ? "bg-blue-500/15 text-blue-300 font-medium" : "text-[#94a3b8]"
                    )}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="h-14 border-b border-[#8b5cf6]/20 bg-[#09071a]/80 backdrop-blur-xl px-4 md:px-6 flex items-center justify-between gap-4 sticky top-0 z-30">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="md:hidden p-1.5 rounded-lg text-[#94a3b8] hover:bg-[#1b2538]"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            {memberships.length > 0 && (
              <select
                value={activeOrg?.organization_id || ""}
                onChange={(e) => {
                  switchOrg(e.target.value);
                  window.location.reload();
                }}
                aria-label="Active organization"
                className="rounded-lg border border-[#233047] bg-[#151e2e] px-2.5 py-1.5 text-xs font-medium text-[#f1f5f9] max-w-[240px] truncate"
              >
                {memberships.map((m) => (
                  <option key={m.organization_id} value={m.organization_id}>
                    {m.organization_name}
                  </option>
                ))}
              </select>
            )}
            {activeOrg && <Badge tone="neutral">{ROLE_LABELS[activeOrg.role] || activeOrg.role}</Badge>}
            {activeOrg?.is_demo && (
              <Badge tone="warning" className="hidden sm:inline-flex">
                Synthetic Demo Tenant
              </Badge>
            )}
          </div>
          <div className="flex items-center gap-2.5 text-xs text-[#64748b] font-mono">
            <ThemeToggle />
            <Badge
              tone={
                apiStatus === "Connected"
                  ? "success"
                  : apiStatus === "Connecting"
                  ? "neutral"
                  : "danger"
              }
            >
              API: {apiStatus}
            </Badge>
            {apiStatus !== "Connected" && apiStatus !== "Connecting" && (
              <button
                onClick={pollHealth}
                className="text-[11px] underline text-blue-300 hover:text-blue-200 cursor-pointer"
              >
                Retry
              </button>
            )}
            <span className="hidden lg:inline">Engine v1.0.0</span>
          </div>
        </header>

        {/* Synthetic demo banner */}
        {activeOrg?.is_demo && (
          <div className="bg-amber-500/10 border-b border-amber-500/25 px-4 md:px-6 py-1.5 text-xs text-amber-200 flex items-center justify-between gap-2">
            <span>
              <strong>Synthetic Demo Mode:</strong> All historical figures belong to an isolated demo organization. All simulation outputs are calculated live by the real Python engine.
            </span>
            <Link href="/signup" className="underline hover:text-amber-100 whitespace-nowrap font-medium">
              Create your own org
            </Link>
          </div>
        )}

        <main className="flex-1 p-4 md:p-6 max-w-[1600px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
