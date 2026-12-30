"use client";

import React, { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

const THEME_KEY = "fs_theme";

export function useAuraTheme() {
  const [theme, setTheme] = useState<"cosmic-dark" | "aura-light">("cosmic-dark");

  useEffect(() => {
    const saved = window.localStorage.getItem(THEME_KEY);
    if (saved === "aura-light") {
      document.documentElement.setAttribute("data-theme", "aura-light");
      setTheme("aura-light");
    } else {
      document.documentElement.removeAttribute("data-theme");
      setTheme("cosmic-dark");
    }
  }, []);

  const toggle = () => {
    const next = theme === "aura-light" ? "cosmic-dark" : "aura-light";
    setTheme(next);
    window.localStorage.setItem(THEME_KEY, next);
    if (next === "aura-light") {
      document.documentElement.setAttribute("data-theme", "aura-light");
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
  };

  return { theme, isLight: theme === "aura-light", toggle };
}

export function ThemeToggle() {
  const { isLight, toggle } = useAuraTheme();
  return (
    <button
      type="button"
      onClick={toggle}
      title={isLight ? "Switch to Cosmic Dark" : "Switch to Aura Light"}
      className="inline-flex items-center gap-1.5 rounded-full border border-[#8b5cf6]/30 bg-[#1a153c]/70 px-2.5 py-1 text-[11px] font-medium text-[#e9d5ff] hover:border-pink-400/50 transition-colors cursor-pointer fs-theme-btn"
    >
      {isLight ? <Moon className="h-3.5 w-3.5 text-violet-600" /> : <Sun className="h-3.5 w-3.5 text-amber-300" />}
      <span>{isLight ? "Cosmic Dark" : "Aura Light"}</span>
    </button>
  );
}
