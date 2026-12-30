"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  BarChart3,
  Brain,
  CheckCircle2,
  Compass,
  Cpu,
  Flame,
  GitBranch,
  Lock,
  Sparkles,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card } from "@/components/ui/Primitives";
import { HeroGlobe3D } from "@/components/three/HeroGlobe3D";
import { AmbientBackdrop } from "@/components/three/AmbientBackdrop";
import { ThemeToggle } from "@/components/ThemeToggle";

export default function LandingPage() {
  const { startDemoSession } = useAuth();
  const router = useRouter();
  const [demoLoading, setDemoLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const handleDemo = async () => {
    setDemoLoading(true);
    setErr(null);
    try {
      await startDemoSession();
      router.push("/survival");
    } catch (e: any) {
      setErr(e.message || "Could not launch synthetic demo session. Ensure the API server is running on port 8000.");
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <div className="min-h-screen relative text-[#f5f3ff]">
      <AmbientBackdrop />

      {/* Top Glass Header */}
      <header className="border-b border-[#8b5cf6]/20 bg-[#070615]/75 backdrop-blur-xl sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl fs-gradient-btn flex items-center justify-center font-mono text-xs font-bold text-white">
              FS
            </div>
            <span className="font-bold tracking-tight text-base">Futurescape</span>
            <Badge tone="accent" className="hidden sm:inline-flex">AI Reality Simulator</Badge>
          </div>
          <div className="flex items-center gap-3">
            <ThemeToggle />
            <Link href="/login" className="text-sm text-[#c4b5fd] hover:text-white transition-colors">
              Sign in
            </Link>
            <Link href="/signup">
              <Button size="sm">Create workspace</Button>
            </Link>
          </div>
        </div>
      </header>

      {/* 3D Globe Hero */}
      <section className="max-w-7xl mx-auto px-6 pt-12 pb-10 grid lg:grid-cols-12 gap-8 items-center">
        <div className="lg:col-span-6 space-y-6">
          <Badge tone="accent">
            <Sparkles className="h-3 w-3 text-pink-300" /> Next-Gen Startup Decision Intelligence
          </Badge>
          <h1 className="text-4xl md:text-5xl xl:text-[54px] font-bold tracking-tight leading-[1.08]">
            Simulate the consequences.{" "}
            <span className="fs-gradient-text">Decide with confidence.</span>
          </h1>
          <p className="text-base md:text-lg text-[#c4b5fd]/85 max-w-xl leading-relaxed">
            Before making an expensive business decision in the real world, test it in a simulated world.
            Real deterministic, Monte Carlo, Hiring, Runway &amp; Digital Twin engines — explained by a grounded AI Co-Founder.
          </p>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <Button size="lg" onClick={handleDemo} disabled={demoLoading}>
              {demoLoading ? "Launching demo..." : "Explore Synthetic Demo"}
              <ArrowRight className="h-4 w-4" />
            </Button>
            <Link href="/signup">
              <Button size="lg" variant="secondary">
                Launch Your Workspace
              </Button>
            </Link>
          </div>
          {err && (
            <div className="rounded-xl border border-rose-500/35 bg-rose-950/30 px-4 py-2 text-xs text-rose-200 max-w-lg">
              {err}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-4 text-xs text-[#94a3b8] pt-1">
            <span className="flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> PCG64 Monte Carlo Engine</span>
            <span className="flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-cyan-400" /> Interactive 3D Digital Twin</span>
            <span className="flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-pink-400" /> Zero Fabricated Numbers</span>
          </div>
        </div>

        {/* 3D Animated Holographic Globe */}
        <div className="lg:col-span-6 flex items-center justify-center relative">
          <HeroGlobe3D size={440} />
          <div className="hidden sm:block absolute bottom-6 left-4 fs-glass rounded-xl px-3.5 py-2.5 text-xs border border-pink-400/25">
            <div className="text-[10px] font-mono uppercase text-pink-300">What-If Grid</div>
            <div className="font-mono font-semibold text-white">125 Combinations / Run</div>
          </div>
          <div className="hidden sm:block absolute top-10 right-2 fs-glass rounded-xl px-3.5 py-2.5 text-xs border border-cyan-400/25">
            <div className="text-[10px] font-mono uppercase text-cyan-300">Uncertainty Bands</div>
            <div className="font-mono font-semibold text-white">P10 • P50 • P90</div>
          </div>
        </div>
      </section>

      {/* Module Showcase Grid */}
      <section className="max-w-7xl mx-auto px-6 py-10 border-t border-[#8b5cf6]/20">
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {[
            { icon: Flame, title: "Startup Survival & Runway", desc: "Calculate burn, runway, shortage probability via Monte Carlo, and compare lean vs growth strategies.", color: "text-pink-400" },
            { icon: Brain, title: "AI Startup Co-Founder", desc: "Tool-grounded scenario agent that reads your real profile, detects risks, and proposes approved actions.", color: "text-purple-400" },
            { icon: Cpu, title: "3D Business Digital Twin", desc: "Interactive orbiting ecosystem representing cash, revenue, burn, team, marketing, and operations.", color: "text-cyan-400" },
            { icon: GitBranch, title: "125-Combo What-If Engine", desc: "Sweep marketing, pricing, and expense multipliers simultaneously to surface resilient winning paths.", color: "text-blue-400" },
            { icon: Compass, title: "Market, Competitors & Regret", desc: "Bottom-up TAM/SAM/SOM, cited competitor tracking, decision memory, and expected vs actual analysis.", color: "text-emerald-400" },
            { icon: Lock, title: "Enterprise Security & RBAC", desc: "Multi-tenant isolation, 6 RBAC roles, scrypt + JWT revocation, audit logs, AWS S3 & Stripe hooks.", color: "text-amber-300" },
          ].map((m) => {
            const Icon = m.icon;
            return (
              <Card key={m.title} className="p-5 space-y-2.5">
                <div className={`h-10 w-10 rounded-xl bg-gradient-to-br from-pink-500/15 via-violet-500/15 to-cyan-500/15 border border-violet-400/30 flex items-center justify-center ${m.color}`}>
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="text-sm font-semibold">{m.title}</h3>
                <p className="text-xs text-[#a5b4fc]/80 leading-relaxed">{m.desc}</p>
              </Card>
            );
          })}
        </div>
      </section>

      {/* Honest Positioning */}
      <section className="max-w-7xl mx-auto px-6 pb-16">
        <Card className="p-6 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="space-y-1 max-w-2xl">
            <div className="text-[11px] font-mono uppercase tracking-wider text-cyan-300 flex items-center gap-1.5">
              <BarChart3 className="h-3.5 w-3.5" /> Grounded Simulation Architecture
            </div>
            <p className="text-xs text-[#a5b4fc]/85 leading-relaxed">
              Synthetic demo runs inside an isolated tenant (<span className="font-mono text-white">Northstar Goods Co.</span>) using live Python/NumPy calculations — never mixed with customer data.
              Real organizations always control and audit their own datasets, assumptions, and approvals.
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={handleDemo} disabled={demoLoading}>
            Open Demo <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </Card>
      </section>
    </div>
  );
}
