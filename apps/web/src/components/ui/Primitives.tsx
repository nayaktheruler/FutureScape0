"use client";

import React from "react";
import { AlertTriangle, Loader2, ShieldAlert } from "lucide-react";
import { cn } from "@/lib/format";

export function Card({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "fs-glass fs-glass-hover rounded-2xl text-[#f5f3ff]",
        className
      )}
    >
      {children}
    </div>
  );
}

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: React.ReactNode;
  tone?: "neutral" | "accent" | "success" | "warning" | "danger";
  className?: string;
}) {
  const tones = {
    neutral: "bg-[#1a153c]/90 text-[#c4b5fd] border-[#8b5cf6]/25",
    accent: "fs-pill-glow text-[#e9d5ff]",
    success: "bg-emerald-500/15 text-emerald-300 border-emerald-400/35",
    warning: "bg-amber-500/15 text-amber-200 border-amber-400/35",
    danger: "bg-rose-500/15 text-rose-200 border-rose-400/35",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium whitespace-nowrap",
        tones[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

export function Button({
  children,
  variant = "primary",
  size = "md",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
}) {
  const variants = {
    primary: "fs-gradient-btn text-white border border-pink-400/30",
    secondary: "bg-[#1a153c]/85 hover:bg-[#261e57] text-[#f5f3ff] border border-[#8b5cf6]/35 hover:border-cyan-400/45",
    ghost: "bg-transparent hover:bg-[#1a153c]/70 text-[#c4b5fd] hover:text-white border border-transparent",
    danger: "bg-rose-500/15 hover:bg-rose-500/25 text-rose-200 border border-rose-400/40",
  };
  const sizes = {
    sm: "px-3 py-1.5 text-xs rounded-lg",
    md: "px-4 py-2 text-sm rounded-xl",
    lg: "px-5 py-2.5 text-sm font-semibold rounded-xl",
  };
  return (
    <button
      {...props}
      className={cn(
        "inline-flex items-center justify-center gap-2 font-medium transition-all cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed",
        variants[variant],
        sizes[size],
        className
      )}
    >
      {children}
    </button>
  );
}

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-16 text-[#a5b4fc]">
      <Loader2 className="h-6 w-6 animate-spin text-[#c084fc]" />
      <p className="text-sm">{label}</p>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
  icon?: React.ReactNode;
}) {
  return (
    <Card className="flex flex-col items-center justify-center p-12 text-center">
      {icon && <div className="mb-3 rounded-xl bg-gradient-to-br from-pink-500/20 to-violet-600/20 border border-violet-400/30 p-3 text-cyan-300">{icon}</div>}
      <h3 className="text-base font-semibold text-[#f5f3ff]">{title}</h3>
      <p className="mt-1 max-w-md text-sm text-[#a5b4fc]/80">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </Card>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <Card className="flex flex-col items-center justify-center border-rose-500/35 bg-rose-950/20 p-10 text-center">
      <AlertTriangle className="mb-2 h-6 w-6 text-rose-400" />
      <h3 className="text-sm font-semibold text-rose-200">Unable to load data</h3>
      <p className="mt-1 max-w-md text-xs text-rose-200/80">{message}</p>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry} className="mt-4">
          Retry
        </Button>
      )}
    </Card>
  );
}

export function PermissionDeniedState({ message = "Your role does not have permission to access this view." }: { message?: string }) {
  return (
    <Card className="flex flex-col items-center justify-center border-amber-400/35 bg-amber-950/15 p-10 text-center">
      <ShieldAlert className="mb-2 h-6 w-6 text-amber-300" />
      <h3 className="text-sm font-semibold text-amber-200">Access Restricted</h3>
      <p className="mt-1 max-w-md text-xs text-amber-200/80">{message}</p>
    </Card>
  );
}

export function Input({
  className,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={cn(
        "w-full rounded-xl border border-[#8b5cf6]/30 bg-[#0b091c]/85 px-3 py-2 text-sm text-[#f5f3ff] placeholder:text-[#6e6c9e] focus:border-[#22d3ee] focus:outline-none transition-colors",
        className
      )}
    />
  );
}

export function Select({
  className,
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={cn(
        "w-full rounded-xl border border-[#8b5cf6]/30 bg-[#0b091c]/90 px-3 py-2 text-sm text-[#f5f3ff] focus:border-[#22d3ee] focus:outline-none transition-colors",
        className
      )}
    >
      {children}
    </select>
  );
}

export function Textarea({
  className,
  ...props
}: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      {...props}
      className={cn(
        "w-full rounded-xl border border-[#8b5cf6]/30 bg-[#0b091c]/85 px-3 py-2 text-sm text-[#f5f3ff] placeholder:text-[#6e6c9e] focus:border-[#22d3ee] focus:outline-none transition-colors",
        className
      )}
    />
  );
}
