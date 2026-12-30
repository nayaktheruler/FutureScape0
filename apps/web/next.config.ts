import path from "node:path";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Prevent dual-lockfile warning locally without affecting Vercel standalone root tracing
  ...(process.env.VERCEL ? {} : { outputFileTracingRoot: path.join(__dirname, "../..") }),
  // Prevent `next build` from corrupting a running `next dev` server's `.next` directory
  distDir: process.env.NODE_ENV === "development" ? ".next-dev" : ".next",
};

export default nextConfig;
