"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import ThemeToggle from "@/components/ThemeToggle";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

const DEMO_USERS = [
  { id: "HC-1042", pill: "HC-1042 · Beat", tier: "TIER-1 BEAT" },
  { id: "SI-2089", pill: "SI-2089 · IO", tier: "TIER-2 IO" },
  { id: "ACP-3001", pill: "ACP-3001 · Command", tier: "TIER-3 COMMAND" },
];

export default function LoginPage() {
  const router = useRouter();
  const [agencyName, setAgencyName] = useState("Law Enforcement Agency");
  const [serviceId, setServiceId] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetch(`${API}/health`)
      .then((r) => r.json())
      .then((d) => {
        if (d.agency) setAgencyName(d.agency);
      })
      .catch(() => {});
  }, []);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await fetch(`${API}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ service_id: serviceId, password }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail ?? "Authentication failed.");
        return;
      }
      sessionStorage.setItem("csrf_token", data.csrf_token);
      sessionStorage.setItem("officer", JSON.stringify(data));
      router.push("/console");
    } catch {
      setError("Cannot reach local server. Ensure the backend service is running.");
    } finally {
      setLoading(false);
    }
  }

  function fillDemo(id: string) {
    setServiceId(id);
    setPassword("Pass@1234");
    setError("");
  }

  return (
    <div className="min-h-screen dot-grid-bg dark:bg-[#0A0E14] flex flex-col items-center justify-center px-4 py-10 relative">
      {/* Top status bar */}
      <div className="fixed top-0 left-0 right-0 h-8 bg-zinc-950 dark:bg-[#0A0E14] text-zinc-200 text-[11px] font-mono flex items-center justify-center gap-2 tracking-wider border-b border-zinc-800 dark:border-[#1E293B]">
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 dark:bg-emerald-400 animate-pulse" />
        AIR-GAPPED LOCAL CPU RUNTIME — ZERO EXTERNAL NETWORK CALLS
      </div>

      {/* Top-right Theme Toggle */}
      <div className="fixed top-11 right-4 z-20">
        <ThemeToggle />
      </div>

      {/* Centered 420px architectural card */}
      <div className="w-full max-w-[420px] mt-6 bg-white dark:bg-[#111622] border border-zinc-200 dark:border-[#1E293B] rounded-xl shadow-sm dark:shadow-2xl p-7 transition-all duration-150">
        {/* Monochrome Shield/Scales Emblem */}
        <div className="flex flex-col items-center text-center mb-6">
          <div className="w-11 h-11 rounded-lg border border-zinc-200 bg-zinc-50 dark:bg-[#172033] dark:text-[#38BDF8] dark:border dark:border-[#38BDF8]/30 flex items-center justify-center mb-3.5">
            <svg
              className="w-6 h-6 text-zinc-950 dark:text-[#38BDF8]"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.75"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              <path d="M12 7v8" />
              <path d="M8.5 10.5h7" />
              <path d="M9 15h6" />
            </svg>
          </div>
          <span className="text-[11px] font-mono text-zinc-500 dark:text-slate-400 uppercase tracking-widest mb-1">
            NyayaCore Enterprise
          </span>
          <h1 className="text-xl font-semibold text-zinc-950 dark:text-slate-100 tracking-tight">
            {agencyName}
          </h1>
          <p className="text-xs text-zinc-500 dark:text-slate-400 mt-1">
            Air-Gapped Statutory &amp; Procedural Intelligence
          </p>
        </div>

        <form onSubmit={handleLogin} className="space-y-4">
          <div>
            <label className="block text-[11px] font-semibold text-zinc-700 dark:text-slate-300 uppercase tracking-wider mb-1.5">
              Service ID
            </label>
            <input
              type="text"
              value={serviceId}
              onChange={(e) => setServiceId(e.target.value.toUpperCase())}
              placeholder="e.g. ACP-3001"
              required
              autoComplete="username"
              className="w-full border border-zinc-200 rounded-lg px-3 py-2 text-sm font-mono text-zinc-950 bg-white placeholder:text-zinc-400 focus:border-zinc-900 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-[#38BDF8] transition-all duration-150"
            />
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-zinc-700 dark:text-slate-300 uppercase tracking-wider mb-1.5">
              Password
            </label>
            <div className="relative">
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password"
                required
                autoComplete="current-password"
                className="w-full border border-zinc-200 rounded-lg pl-3 pr-10 py-2 text-sm text-zinc-950 bg-white placeholder:text-zinc-400 focus:border-zinc-900 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-[#38BDF8] transition-all duration-150"
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-zinc-400 hover:text-zinc-800 dark:text-slate-500 dark:hover:text-slate-200 p-1 transition-colors"
              >
                {showPassword ? (
                  <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                    <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94" />
                    <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19" />
                    <line x1="1" y1="1" x2="23" y2="23" />
                  </svg>
                ) : (
                  <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                    <circle cx="12" cy="12" r="3" />
                  </svg>
                )}
              </button>
            </div>
          </div>

          {error && (
            <div className="flex items-start gap-2 text-xs text-zinc-900 bg-zinc-100 border border-zinc-300 border-l-2 border-l-zinc-950 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-500/40 dark:border-l-rose-400 rounded-md px-3 py-2">
              <svg className="w-4 h-4 text-zinc-900 dark:text-rose-400 shrink-0 mt-0.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="12" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
              </svg>
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-zinc-950 hover:bg-zinc-800 text-white font-medium text-sm py-2.5 rounded-lg dark:bg-[#0EA5E9] dark:text-slate-950 dark:font-semibold dark:hover:bg-[#38BDF8] transition-all duration-150 disabled:opacity-60"
          >
            {loading ? "Authenticating…" : "Sign In to Console"}
          </button>
        </form>

        {/* Demo Clearance Switcher */}
        <div className="mt-6 pt-5 border-t border-zinc-200 dark:border-[#1E293B]">
          <div className="flex items-center justify-between mb-2.5">
            <span className="text-[11px] font-medium text-zinc-500 dark:text-slate-400 uppercase tracking-wider">
              Demo Clearance Switcher
            </span>
            <span className="text-[11px] font-mono text-zinc-400 dark:text-slate-500">Pass@1234</span>
          </div>
          <div className="grid grid-cols-3 gap-1.5">
            {DEMO_USERS.map((u) => (
              <button
                key={u.id}
                type="button"
                onClick={() => fillDemo(u.id)}
                title={u.tier}
                className={`text-[11px] font-mono border rounded-md px-2 py-1.5 text-center transition-all duration-150 ${
                  serviceId === u.id
                    ? "bg-zinc-950 text-white border-zinc-950 dark:bg-[#131C2E] dark:text-[#38BDF8] dark:border-[#38BDF8]/50"
                    : "bg-zinc-50 text-zinc-700 border-zinc-200 hover:border-zinc-400 hover:bg-zinc-100 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-300 dark:hover:border-[#38BDF8]/50"
                }`}
              >
                {u.pill}
              </button>
            ))}
          </div>
        </div>
      </div>

      <p className="text-center text-[11px] text-zinc-500 dark:text-slate-500 mt-5">
        Authorized personnel only. All queries and exports are cryptographically audited.
      </p>
    </div>
  );
}
