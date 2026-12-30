/**
 * Futurescape — One-Command Cross-Platform Dev Orchestrator
 *
 * Usage:
 *   npm run dev          Start backend API + frontend web (+ worker if REDIS_URL set)
 *   npm run dev:worker   Start backend API + frontend web + standalone worker
 *   npm run dev:api      Start backend API only
 *   npm run dev:web      Start frontend web only
 *   npm run health       Run preflight, DB, and live API health checks without launching
 *   npm run migrate      Run Alembic migrations (upgrade head)
 *   npm run test         Run backend pytest suite
 *   node scripts/dev.mjs --ensure-deps  Verify frontend node_modules & Python venv
 */

import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const API_DIR = path.join(ROOT, "apps", "api");
const WEB_DIR = path.join(ROOT, "apps", "web");
const WORKER_DIR = path.join(ROOT, "apps", "worker");
const IS_WIN = process.platform === "win32";

const VENV_PYTHON = IS_WIN
  ? path.join(API_DIR, ".venv", "Scripts", "python.exe")
  : path.join(API_DIR, ".venv", "bin", "python");
const VENV_UVICORN = IS_WIN
  ? path.join(API_DIR, ".venv", "Scripts", "uvicorn.exe")
  : path.join(API_DIR, ".venv", "bin", "uvicorn");
const VENV_ALEMBIC = IS_WIN
  ? path.join(API_DIR, ".venv", "Scripts", "alembic.exe")
  : path.join(API_DIR, ".venv", "bin", "alembic");

const args = new Set(process.argv.slice(2));
const MODE_CHECK = args.has("--check");
const MODE_ENSURE_DEPS = args.has("--ensure-deps");
const MODE_MIGRATE = args.has("--migrate");
const MODE_TEST = args.has("--test");
const WITH_WORKER = args.has("--worker");
const API_ONLY = args.has("--api-only");
const WEB_ONLY = args.has("--web-only");

const children = [];
let shuttingDown = false;

function readEnvFile(filePath) {
  const map = {};
  if (!fs.existsSync(filePath)) return map;
  for (const rawLine of fs.readFileSync(filePath, "utf8").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const eq = line.indexOf("=");
    if (eq === -1) continue;
    const key = line.slice(0, eq).trim();
    const val = line.slice(eq + 1).trim();
    map[key] = val;
  }
  return map;
}

function isPortOpen(port, host = "127.0.0.1") {
  return new Promise((resolve) => {
    const sock = net.createConnection({ port, host });
    sock.setTimeout(600);
    sock.once("connect", () => {
      sock.destroy();
      resolve(true);
    });
    sock.once("error", () => resolve(false));
    sock.once("timeout", () => {
      sock.destroy();
      resolve(false);
    });
  });
}

async function isPortOccupied(port) {
  if (await isPortOpen(port, "127.0.0.1")) return true;
  if (await isPortOpen(port, "::1")) return true;
  return false;
}

async function fetchJson(url, timeoutMs = 2500) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, { signal: controller.signal });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

async function fetchFuturescapeWeb(url, timeoutMs = 10000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, { signal: controller.signal });
    if (res.status < 200 || res.status >= 400) return false;
    const html = await res.text();
    return html.includes("Futurescape");
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

async function waitFor(checkFn, timeoutMs, intervalMs = 500) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const result = await checkFn();
    if (result) return result;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  return null;
}

function checkDatabaseDirect() {
  if (!fs.existsSync(VENV_PYTHON)) {
    return { ok: false, dialect: "unknown", error: "Python virtualenv missing" };
  }
  const code = `
import json, sys
sys.path.insert(0, r"${API_DIR.replace(/\\/g, "\\\\")}")
from sqlalchemy import text
from app.core.database import engine
try:
    with engine.connect() as conn:
        val = conn.execute(text("SELECT 1")).scalar()
    print(json.dumps({"ok": val == 1, "dialect": engine.dialect.name}))
except Exception as exc:
    print(json.dumps({"ok": False, "dialect": engine.dialect.name, "error": exc.__class__.__name__}))
`;
  const res = spawnSync(VENV_PYTHON, ["-c", code], { encoding: "utf8", timeout: 10000 });
  if (res.status !== 0) {
    return { ok: false, dialect: "unknown", error: (res.stderr || "DB probe failed").trim().slice(0, 120) };
  }
  try {
    const line = res.stdout.trim().split(/\r?\n/).pop();
    return JSON.parse(line);
  } catch {
    return { ok: false, dialect: "unknown", error: "Invalid DB probe output" };
  }
}

function ensureFrontendDeps() {
  const webModules = path.join(WEB_DIR, "node_modules");
  if (!fs.existsSync(webModules)) {
    console.log("[setup] Installing apps/web dependencies...");
    const cmd = IS_WIN ? "npm.cmd" : "npm";
    const r = spawnSync(cmd, ["install", "--legacy-peer-deps"], {
      cwd: WEB_DIR,
      stdio: "inherit",
      shell: IS_WIN,
    });
    if (r.status !== 0) {
      throw new Error("Failed to install apps/web dependencies.");
    }
  }
}

function killChildTree(child) {
  if (!child || child.killed || child.exitCode !== null) return;
  try {
    if (IS_WIN) {
      spawnSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], { stdio: "ignore" });
    } else {
      try {
        process.kill(-child.pid, "SIGTERM");
      } catch {
        child.kill("SIGTERM");
      }
    }
  } catch {
    // ignore already exited
  }
}

function cleanupAndExit(code = 0) {
  if (shuttingDown) return;
  shuttingDown = true;
  if (children.length > 0) {
    console.log("\n[futurescape] Stopping child processes...");
    for (const c of children) killChildTree(c);
  }
  process.exit(code);
}

process.on("SIGINT", () => cleanupAndExit(0));
process.on("SIGTERM", () => cleanupAndExit(0));
process.on("exit", () => {
  for (const c of children) killChildTree(c);
});

function prefixOutput(stream, tag, color) {
  const reset = "\x1b[0m";
  let buf = "";
  stream.on("data", (chunk) => {
    buf += chunk.toString();
    const lines = buf.split(/\r?\n/);
    buf = lines.pop() ?? "";
    for (const line of lines) {
      if (line.trim()) console.log(`${color}[${tag}]${reset} ${line}`);
    }
  });
}

function spawnManaged(tag, color, cmd, cmdArgs, cwd, envOverrides = {}) {
  const child = spawn(cmd, cmdArgs, {
    cwd,
    env: { ...process.env, ...envOverrides },
    stdio: ["ignore", "pipe", "pipe"],
    shell: IS_WIN && (cmd.endsWith(".cmd") || cmd === "npm"),
    detached: !IS_WIN,
  });
  children.push(child);
  prefixOutput(child.stdout, tag, color);
  prefixOutput(child.stderr, tag, color);
  child.on("exit", (code, signal) => {
    if (!shuttingDown && code !== 0 && code !== null) {
      console.error(`\x1b[31m[${tag}] exited unexpectedly (code=${code}, signal=${signal})\x1b[0m`);
    }
  });
  return child;
}

function printDashboard({ webStatus, webUrl, apiStatus, apiUrl, dbStatus, dbDialect, healthStatus, workerStatus, overall, showHint = true }) {
  const pad = (s, n) => String(s).padEnd(n, " ");
  console.log("");
  console.log("\x1b[35m╔════════════════════════════════════════════════════════════╗\x1b[0m");
  console.log("\x1b[35m║\x1b[0m          \x1b[1mFUTURESCAPE — STARTUP DASHBOARD\x1b[0m                   \x1b[35m║\x1b[0m");
  console.log("\x1b[35m╠════════════════════════════════════════════════════════════╣\x1b[0m");
  console.log(`\x1b[35m║\x1b[0m  Frontend     : ${pad(webStatus, 10)} ${pad(webUrl || "—", 31)} \x1b[35m║\x1b[0m`);
  console.log(`\x1b[35m║\x1b[0m  Backend      : ${pad(apiStatus, 10)} ${pad(apiUrl || "—", 31)} \x1b[35m║\x1b[0m`);
  console.log(`\x1b[35m║\x1b[0m  Database     : ${pad(dbStatus, 10)} ${pad(dbDialect || "—", 31)} \x1b[35m║\x1b[0m`);
  console.log(`\x1b[35m║\x1b[0m  API Health   : ${pad(healthStatus, 42)} \x1b[35m║\x1b[0m`);
  if (workerStatus) {
    console.log(`\x1b[35m║\x1b[0m  Worker       : ${pad(workerStatus, 42)} \x1b[35m║\x1b[0m`);
  }
  console.log("\x1b[35m╠════════════════════════════════════════════════════════════╣\x1b[0m");
  console.log(`\x1b[35m║\x1b[0m  Application  : \x1b[1m${pad(overall, 42)}\x1b[0m \x1b[35m║\x1b[0m`);
  console.log("\x1b[35m╚════════════════════════════════════════════════════════════╝\x1b[0m");
  if (showHint) {
    console.log("  Press Ctrl+C to stop all managed services.\n");
  } else {
    console.log("");
  }
}

async function runPreflight() {
  const envPath = path.join(ROOT, ".env");
  const webEnvPath = path.join(WEB_DIR, ".env.local");
  const env = readEnvFile(envPath);
  const issues = [];

  if (!fs.existsSync(envPath)) {
    issues.push("Missing root .env file (copy from .env.example).");
  } else {
    for (const reqKey of ["JWT_SECRET_KEY", "DATABASE_URL"]) {
      if (!env[reqKey] || env[reqKey].includes("CHANGE_ME")) {
        issues.push(`Environment variable ${reqKey} is missing or still uses placeholder value.`);
      }
    }
  }
  if (!fs.existsSync(webEnvPath)) {
    issues.push("Missing apps/web/.env.local (create with NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000).");
  }
  if (!fs.existsSync(VENV_PYTHON)) {
    issues.push("Python virtualenv not found at apps/api/.venv. Create it with Python 3.11 and install requirements.txt.");
  }
  const dbCheck = checkDatabaseDirect();
  if (!dbCheck.ok) {
    issues.push(`Database connectivity check failed (${dbCheck.error || "unreachable"}).`);
  }

  return { env, issues, dbCheck };
}

async function main() {
  if (MODE_ENSURE_DEPS) {
    ensureFrontendDeps();
    if (!fs.existsSync(VENV_PYTHON)) {
      console.warn("[setup] Warning: apps/api/.venv not found. Create it before running npm run dev.");
    } else {
      console.log("[setup] Dependencies verified (frontend node_modules & Python venv ready).");
    }
    return;
  }

  if (MODE_MIGRATE) {
    if (!fs.existsSync(VENV_ALEMBIC)) throw new Error("Alembic not found in apps/api/.venv.");
    const r = spawnSync(VENV_ALEMBIC, ["upgrade", "head"], { cwd: API_DIR, stdio: "inherit" });
    process.exit(r.status ?? 1);
  }

  if (MODE_TEST) {
    if (!fs.existsSync(VENV_PYTHON)) throw new Error("Python venv not found in apps/api/.venv.");
    const r = spawnSync(VENV_PYTHON, ["-m", "pytest", "-v"], { cwd: API_DIR, stdio: "inherit" });
    process.exit(r.status ?? 1);
  }

  console.log("[futurescape] Running preflight checks...");
  ensureFrontendDeps();
  const { env, issues, dbCheck } = await runPreflight();

  const apiPort = Number(env.API_PORT || 8000);
  const preferredWebPort = Number(env.WEB_PORT || 3000);
  const apiUrl = `http://127.0.0.1:${apiPort}`;

  if (issues.length > 0) {
    console.error("\n\x1b[31m[futurescape] Preflight errors detected:\x1b[0m");
    for (const msg of issues) console.error(`  - ${msg}`);
    if (MODE_CHECK) process.exit(1);
    process.exit(1);
  }

  if (MODE_CHECK) {
    const health = await fetchJson(`${apiUrl}/api/health`);
    let activeWebUrl = null;
    for (const candidate of [preferredWebPort, 3001, 3002]) {
      if (await fetchFuturescapeWeb(`http://localhost:${candidate}/`, 8000)) {
        activeWebUrl = `http://localhost:${candidate}`;
        break;
      }
    }
    printDashboard({
      webStatus: activeWebUrl ? "RUNNING" : "STOPPED",
      webUrl: activeWebUrl || "Not running",
      apiStatus: health ? "RUNNING" : "STOPPED",
      apiUrl: health ? apiUrl : "Not running",
      dbStatus: dbCheck.ok ? "CONNECTED" : "FAILED",
      dbDialect: dbCheck.dialect,
      healthStatus: health?.available ? "HEALTHY" : "UNAVAILABLE",
      overall: health?.available && activeWebUrl ? "READY" : "NOT READY",
      showHint: false,
    });
    process.exit(health?.available && dbCheck.ok ? 0 : 1);
  }

  // --- 1. Backend API (Ordered first + duplicate avoidance) ---
  let apiStatus = "SKIPPED";
  let healthJson = null;
  if (!WEB_ONLY) {
    const existingHealth = await fetchJson(`${apiUrl}/api/health`);
    if (existingHealth && existingHealth.service === "futurescape-api") {
      console.log(`[api] Futurescape API already running and healthy on ${apiUrl} (reusing).`);
      apiStatus = "RUNNING";
      healthJson = existingHealth;
    } else if (await isPortOccupied(apiPort)) {
      console.error(`\x1b[31m[api] Port ${apiPort} is occupied by another process. Free port ${apiPort} or change API_PORT in .env.\x1b[0m`);
      process.exit(1);
    } else {
      console.log(`[api] Starting FastAPI backend on ${apiUrl}...`);
      spawnManaged(
        "api",
        "\x1b[36m",
        VENV_UVICORN,
        ["app.main:app", "--host", "127.0.0.1", "--port", String(apiPort), "--reload"],
        API_DIR
      );
      healthJson = await waitFor(async () => {
        const h = await fetchJson(`${apiUrl}/api/health`, 2000);
        return h && h.available ? h : null;
      }, 25000, 500);
      if (!healthJson) {
        console.error("\x1b[31m[api] Backend failed health check at /api/health within 25s.\x1b[0m");
        cleanupAndExit(1);
      }
      apiStatus = "RUNNING";
    }
  }

  // --- 2. Frontend Web (Avoid duplicates + smart fallback 3000 -> 3001) ---
  let webStatus = "SKIPPED";
  let webUrl = "—";
  if (!API_ONLY) {
    // Check if Futurescape web is already serving on preferred port or 3001
    let alreadyRunningUrl = null;
    for (const candidate of [preferredWebPort, 3001, 3002]) {
      if (await fetchFuturescapeWeb(`http://localhost:${candidate}/`, 8000)) {
        alreadyRunningUrl = `http://localhost:${candidate}`;
        break;
      }
    }
    if (alreadyRunningUrl) {
      console.log(`[web] Futurescape frontend already running on ${alreadyRunningUrl} (reusing).`);
      webStatus = "RUNNING";
      webUrl = alreadyRunningUrl;
    } else {
      let chosenPort = null;
      for (const candidate of [preferredWebPort, 3001, 3002, 3003]) {
        if (!(await isPortOccupied(candidate))) {
          chosenPort = candidate;
          break;
        }
        console.warn(`[web] Port ${candidate} is occupied by another app — trying next port...`);
      }
      if (!chosenPort) {
        console.error("\x1b[31m[web] No free frontend port found in 3000-3003.\x1b[0m");
        cleanupAndExit(1);
      }
      webUrl = `http://localhost:${chosenPort}`;
      console.log(`[web] Starting Next.js frontend on ${webUrl}...`);
      const npmCmd = IS_WIN ? "npm.cmd" : "npm";
      spawnManaged("web", "\x1b[35m", npmCmd, ["run", "dev", "--", "-p", String(chosenPort)], WEB_DIR, {
        NEXT_PUBLIC_API_BASE_URL: apiUrl,
      });
      const ready = await waitFor(() => fetchFuturescapeWeb(`${webUrl}/`, 8000), 45000, 1000);
      if (!ready) {
        console.error(`\x1b[31m[web] Frontend did not respond at ${webUrl}/ within 45s.\x1b[0m`);
        cleanupAndExit(1);
      }
      webStatus = "RUNNING";
    }
  }

  // --- 3. Optional Standalone Simulation Worker ---
  let workerStatus = null;
  if (WITH_WORKER || (env.REDIS_URL && env.REDIS_URL.trim())) {
    console.log("[worker] Starting standalone simulation worker...");
    spawnManaged("worker", "\x1b[33m", VENV_PYTHON, ["worker.py"], WORKER_DIR);
    workerStatus = "RUNNING";
  }

  const dbConnected = dbCheck.ok || healthJson?.database_status === "Connected";
  const apiHealthy = healthJson?.available === true || API_ONLY === false && WEB_ONLY === true;

  printDashboard({
    webStatus,
    webUrl,
    apiStatus,
    apiUrl: WEB_ONLY ? "—" : apiUrl,
    dbStatus: dbConnected ? "CONNECTED" : "FAILED",
    dbDialect: healthJson?.database_dialect || dbCheck.dialect,
    healthStatus: healthJson?.available ? "HEALTHY" : (WEB_ONLY ? "SKIPPED" : "DEGRADED"),
    workerStatus,
    overall: (WEB_ONLY || apiStatus === "RUNNING") && (API_ONLY || webStatus === "RUNNING") && dbConnected ? "READY" : "DEGRADED",
    showHint: children.length > 0,
  });

  if (children.length === 0) {
    console.log("[futurescape] All services were already running. Nothing new to supervise.");
  }
}

main().catch((err) => {
  console.error(`\x1b[31m[futurescape] Startup error: ${err.message}\x1b[0m`);
  cleanupAndExit(1);
});
