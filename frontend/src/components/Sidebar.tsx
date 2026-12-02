"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import type { OfficerInfo } from "@/app/console/page";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

interface Thread {
  thread_id: string;
  intent: string;
  preview: string;
  last_ts: string;
}

interface Props {
  officer: OfficerInfo;
  currentThread: string | null;
  activeView: string | null;
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
  onSelectThread: (id: string) => void;
  onNewThread: () => void;
}

const INTENT_PRESETS = [
  {
    label: "BNS / BNSS Crosswalk",
    query: "Show me the IPC crosswalk for BNS Section 303(2) theft and Section 304 snatching.",
    icon: "crosswalk",
  },
  {
    label: "SOP Checklist",
    query: "What is the SOP-01 checklist for search, seizure videography under Section 105 BNSS, and forensic visit?",
    icon: "checklist",
  },
  {
    label: "Draft Legal Notice",
    query: "Draft a Section 35(3) BNSS notice of appearance for suspect in a theft case.",
    icon: "draft",
  },
];

function formatRelativeTime(iso: string): string {
  if (!iso) return "";
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "";
  const diffMin = Math.max(0, Math.floor((Date.now() - t) / 60000));
  if (diffMin < 1) return "now";
  if (diffMin < 60) return `${diffMin}m`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h`;
  return `${Math.floor(diffHr / 24)}d`;
}

function PresetIcon({ kind }: { kind: string }) {
  if (kind === "crosswalk") {
    return (
      <svg className="w-3.5 h-3.5 text-zinc-500 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
        <path d="M16 3l4 4-4 4" />
        <path d="M20 7H4" />
        <path d="M8 21l-4-4 4-4" />
        <path d="M4 17h16" />
      </svg>
    );
  }
  if (kind === "checklist") {
    return (
      <svg className="w-3.5 h-3.5 text-zinc-500 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
        <rect x="8" y="2" width="8" height="4" rx="1" />
        <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" />
        <path d="m9 14 2 2 4-4" />
      </svg>
    );
  }
  return (
    <svg className="w-3.5 h-3.5 text-zinc-500 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="8" y1="13" x2="16" y2="13" />
      <line x1="8" y1="17" x2="13" y2="17" />
    </svg>
  );
}

function ThreadIntentIcon({ intent }: { intent: string }) {
  if (intent === "legal_draft") return <PresetIcon kind="draft" />;
  if (intent === "sop_checklist") return <PresetIcon kind="checklist" />;
  return <PresetIcon kind="crosswalk" />;
}

export default function Sidebar({
  officer,
  currentThread,
  activeView,
  mobileOpen = false,
  onCloseMobile,
  onSelectThread,
  onNewThread,
}: Props) {
  const router = useRouter();
  const [threads, setThreads] = useState<Thread[]>([]);
  const [loading, setLoading] = useState(false);
  const [filterText, setFilterText] = useState("");
  const [clearing, setClearing] = useState(false);

  const isAdmin = officer.clearance_tier === "tier_3_command";

  async function handleDeleteThread(e: React.MouseEvent, tid: string) {
    e.preventDefault();
    e.stopPropagation();
    const csrf = sessionStorage.getItem("csrf_token") ?? "";
    try {
      const res = await fetch(`${API}/chat/threads/${encodeURIComponent(tid)}`, {
        method: "DELETE",
        credentials: "include",
        headers: { "X-CSRF-Token": csrf },
      });
      if (!res.ok) return;
      setThreads((prev) => prev.filter((item) => item.thread_id !== tid));
      if (currentThread === tid) {
        onNewThread();
      }
    } catch {}
  }

  async function handleClearAll() {
    if (clearing || threads.length === 0) return;
    if (!window.confirm("Clear all saved case threads from your history?")) return;
    setClearing(true);
    const csrf = sessionStorage.getItem("csrf_token") ?? "";
    try {
      const res = await fetch(`${API}/chat/threads`, {
        method: "DELETE",
        credentials: "include",
        headers: { "X-CSRF-Token": csrf },
      });
      if (res.ok) {
        setThreads([]);
        onNewThread();
      }
    } catch {} finally {
      setClearing(false);
    }
  }

  const fetchThreads = useCallback(() => {
    setLoading(true);
    const csrf = sessionStorage.getItem("csrf_token") ?? "";
    fetch(`${API}/chat/threads`, {
      credentials: "include",
      headers: { "X-CSRF-Token": csrf },
    })
      .then((r) => r.json())
      .then((data) => setThreads(Array.isArray(data) ? data : []))
      .catch(() => setThreads([]))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    fetchThreads();
  }, [currentThread, fetchThreads]);

  useEffect(() => {
    const onUpdated = () => fetchThreads();
    window.addEventListener("nyayacore:threads-updated", onUpdated);
    return () => window.removeEventListener("nyayacore:threads-updated", onUpdated);
  }, [fetchThreads]);

  const filteredThreads = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return threads;
    return threads.filter(
      (t) =>
        (t.preview || "").toLowerCase().includes(q) ||
        t.thread_id.toLowerCase().includes(q)
    );
  }, [threads, filterText]);

  const tierLabel =
    {
      tier_1_beat: "Tier-1 Beat",
      tier_2_io: "Tier-2 IO",
      tier_3_command: "Tier-3 Command",
    }[officer.clearance_tier] ?? officer.clearance_tier;

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 bg-zinc-950/30 z-30 lg:hidden"
          onClick={onCloseMobile}
        />
      )}
      <aside
        className={`${
          mobileOpen ? "fixed inset-y-0 left-0 z-40 flex" : "hidden lg:flex"
        } w-[272px] shrink-0 border-r border-zinc-200 bg-zinc-50/80 dark:bg-[#0D121B] dark:border-[#1E293B] flex-col overflow-hidden`}
      >
        {/* Primary CTA */}
        <div className="p-3 border-b border-zinc-200 dark:border-[#1E293B]">
          <button
            onClick={onNewThread}
            className="w-full bg-zinc-950 hover:bg-zinc-800 text-white text-xs font-medium py-2.5 px-3 rounded-lg shadow-xs dark:bg-[#0EA5E9] dark:text-slate-950 dark:font-semibold dark:hover:bg-[#38BDF8] flex items-center justify-between transition-all duration-150"
          >
            <span>+ New Case Consultation</span>
            <kbd className="font-mono text-[10px] text-zinc-400 bg-zinc-900 border border-zinc-700 dark:bg-slate-950/20 dark:text-slate-950 dark:border-slate-950/20 px-1.5 py-0.5 rounded">
              Ctrl+K
            </kbd>
          </button>
        </div>

        {/* Quick Intents */}
        <div className="px-3 pt-3 pb-2.5 border-b border-zinc-200 dark:border-[#1E293B]">
          <p className="text-[10px] font-semibold text-zinc-400 dark:text-slate-500 uppercase tracking-wider mb-1.5 px-1">
            Quick Intents
          </p>
          <div className="space-y-0.5">
            {INTENT_PRESETS.map((p) => (
              <button
                key={p.label}
                onClick={() => {
                  router.push("/console");
                  onCloseMobile?.();
                  setTimeout(() => {
                    window.dispatchEvent(
                      new CustomEvent("nyayacore:preset", { detail: p.query })
                    );
                  }, 40);
                }}
                className="w-full flex items-center gap-2 text-left text-xs text-zinc-700 hover:text-zinc-950 hover:bg-zinc-200/60 dark:text-slate-300 dark:hover:bg-[#111622] dark:hover:text-white px-2 py-1.5 rounded-md transition-all duration-150"
              >
                <PresetIcon kind={p.icon} />
                <span className="truncate">{p.label}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Case Threads */}
        <div className="flex-1 flex flex-col overflow-hidden px-3 py-2.5">
          <div className="flex items-center justify-between mb-2 px-1">
            <p className="text-[10px] font-semibold text-zinc-400 dark:text-slate-500 uppercase tracking-wider">
              Case Threads
            </p>
            <div className="flex items-center gap-2">
              {threads.length > 0 && (
                <button
                  type="button"
                  onClick={handleClearAll}
                  disabled={clearing}
                  className="text-[10px] font-mono text-zinc-400 hover:text-zinc-900 dark:text-slate-500 dark:hover:text-[#38BDF8] transition-colors disabled:opacity-40"
                >
                  {clearing ? "Clearing…" : "Clear"}
                </button>
              )}
              <span className="text-[10px] font-mono tabular-nums text-zinc-400 dark:text-slate-500">
                {filteredThreads.length}
              </span>
            </div>
          </div>

          <input
            type="text"
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            placeholder="Filter threads..."
            className="w-full border border-zinc-200 rounded-md px-2.5 py-1.5 text-xs bg-white text-zinc-900 placeholder:text-zinc-400 mb-2 focus:border-zinc-900 dark:bg-[#0A0E14] dark:border-[#1E293B] dark:text-slate-200 dark:placeholder:text-slate-500 dark:focus:border-[#38BDF8] transition-all duration-150"
          />

          <div className="flex-1 overflow-y-auto space-y-1 pr-0.5">
            {loading && (
              <p className="text-xs text-zinc-400 dark:text-slate-500 text-center py-4">Loading threads…</p>
            )}
            {!loading && filteredThreads.length === 0 && (
              <p className="text-xs text-zinc-400 dark:text-slate-500 text-center py-4">
                {threads.length === 0 ? "No threads yet." : "No matching threads."}
              </p>
            )}
            {filteredThreads.map((t) => {
              const isActive = !activeView && currentThread === t.thread_id;
              return (
                <div
                  key={t.thread_id}
                  onClick={() => onSelectThread(t.thread_id)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelectThread(t.thread_id);
                    }
                  }}
                  className={`group relative w-full text-left rounded-md px-2.5 py-2 text-xs cursor-pointer transition-all duration-150 ${
                    isActive
                      ? "bg-white border border-zinc-200 shadow-2xs border-l-2 border-l-zinc-950 text-zinc-950 font-medium dark:bg-[#131C2E] dark:text-[#38BDF8] dark:border dark:border-[#38BDF8]/30 dark:border-l-2 dark:border-l-[#38BDF8]"
                      : "text-zinc-600 hover:bg-zinc-200/50 hover:text-zinc-950 border border-transparent dark:text-slate-300 dark:hover:bg-[#111622] dark:hover:text-white"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-0.5">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <ThreadIntentIcon intent={t.intent} />
                      <span className="font-mono text-[10px] text-zinc-400 dark:text-slate-500 truncate">
                        {t.thread_id.slice(0, 8)}
                      </span>
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        onClick={(e) => handleDeleteThread(e, t.thread_id)}
                        title="Delete thread"
                        aria-label="Delete thread"
                        className="opacity-0 group-hover:opacity-100 p-0.5 rounded text-zinc-400 hover:text-zinc-950 dark:text-slate-500 dark:hover:text-rose-400 transition-opacity"
                      >
                        <svg className="w-3 h-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                          <polyline points="3 6 5 6 21 6" />
                          <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                          <path d="M10 11v6" />
                          <path d="M14 11v6" />
                        </svg>
                      </button>
                      <span className="font-mono text-[10px] tabular-nums text-zinc-400 dark:text-slate-500">
                        {formatRelativeTime(t.last_ts)}
                      </span>
                    </div>
                  </div>
                  <div className="truncate">{t.preview || "(untitled consultation)"}</div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Admin Section (tier_3_command only) */}
        {isAdmin && (
          <div className="p-3 border-t border-zinc-200 dark:border-[#1E293B]">
            <p className="text-[10px] font-semibold text-zinc-400 dark:text-slate-500 uppercase tracking-wider mb-1.5 px-1">
              Administration
            </p>
            <div className="space-y-1">
              <button
                onClick={() => {
                  onCloseMobile?.();
                  router.push("/console?view=vault");
                }}
                className={`w-full flex items-center gap-2 text-left text-xs px-2.5 py-1.5 rounded-md transition-all duration-150 ${
                  activeView === "vault"
                    ? "bg-zinc-950 text-white font-medium dark:bg-[#131C2E] dark:text-[#38BDF8] dark:border dark:border-[#38BDF8]/30 dark:border-l-2 dark:border-l-[#38BDF8]"
                    : "text-zinc-700 hover:bg-zinc-200/60 dark:text-slate-300 dark:hover:bg-[#111622] dark:hover:text-white"
                }`}
              >
                <svg className="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                  <ellipse cx="12" cy="5" rx="9" ry="3" />
                  <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
                  <path d="M3 12c0 1.66 4 3 9 3s9-1.34 9-3" />
                </svg>
                <span>Document Vault</span>
              </button>
              <button
                onClick={() => {
                  onCloseMobile?.();
                  router.push("/console?view=audit");
                }}
                className={`w-full flex items-center gap-2 text-left text-xs px-2.5 py-1.5 rounded-md transition-all duration-150 ${
                  activeView === "audit"
                    ? "bg-zinc-950 text-white font-medium dark:bg-[#131C2E] dark:text-[#38BDF8] dark:border dark:border-[#38BDF8]/30 dark:border-l-2 dark:border-l-[#38BDF8]"
                    : "text-zinc-700 hover:bg-zinc-200/60 dark:text-slate-300 dark:hover:bg-[#111622] dark:hover:text-white"
                }`}
              >
                <svg className="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                  <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                  <polyline points="14 2 14 8 20 8" />
                  <line x1="9" y1="15" x2="15" y2="15" />
                </svg>
                <span>Audit Ledger</span>
              </button>
            </div>
          </div>
        )}

        {/* Bottom Officer Card */}
        <div className="p-3 border-t border-zinc-200 bg-white dark:border-[#1E293B] dark:bg-[#0A0E14]/60 dark:text-slate-300">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono font-medium text-zinc-900 dark:text-slate-200">{officer.service_id}</span>
            <span className="text-[10px] font-mono text-zinc-500 dark:text-slate-400">{tierLabel}</span>
          </div>
          <div className="text-[11px] font-mono text-zinc-400 dark:text-slate-500 truncate mt-0.5">
            {officer.unit_id}
          </div>
        </div>
      </aside>
    </>
  );
}
