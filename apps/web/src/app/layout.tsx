import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { Providers } from "@/components/Providers";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "Futurescape — Simulate the consequences. Decide with confidence.",
  description:
    "AI-assisted, explainable business decision simulation operating system. Real deterministic and Monte Carlo simulation engines.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${mono.variable}`}>
      <body className="font-sans bg-[#0b0f17] text-[#f1f5f9] antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
