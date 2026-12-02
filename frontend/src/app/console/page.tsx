"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Sidebar from "@/components/Sidebar";
import ChatWorkspace from "@/components/ChatWorkspace";
import CitationDrawer from "@/components/CitationDrawer";
import HitlReviewModal from "@/components/HitlReviewModal";
import ThemeToggle from "@/components/ThemeToggle";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

export interface OfficerInfo {
  service_id: string;
  full_name: string;
  unit_id: string;
  clearance_tier: string;
  csrf_token: string;
}

export interface CitationRef {
  doc_id: string;
  page_num: number;
  tag: string;
}

export interface HitlPayload {
  draft: string;
  citations: string[];
  thread_id: string;
}

interface VaultDoc {
  doc_id: string;
  doc_title: string;
  clearance_tier: string;
  chunk_count: number;
  page_range: [number, number];
  pdf_available: boolean;
}

interface AuditEntry {
  id: number;
  timestamp_utc: string;
  service_id: string;
  unit_id: string;
  clearance_tier: string;
  thread_id: string | null;
  intent: string | null;
  query_text: string | null;
  verified_citations: string | null;
  abstained: boolean;
  hitl_status: string | null;
  exported_path: string | null;
}

function tierBadgeClass(tier: string): string {
  if (tier === "tier_3_command") {
    return "bg-zinc-900 text-white border-zinc-900 dark:bg-rose-950/60 dark:border dark:border-rose-500/40 dark:text-rose-300";
  }
  if (tier === "tier_2_io") {
    return "bg-zinc-100 text-zinc-900 border-zinc-300 dark:bg-amber-950/50 dark:border dark:border-amber-500/40 dark:text-amber-300";
  }
  return "bg-white text-zinc-700 border-zinc-200 dark:bg-sky-950/50 dark:border dark:border-sky-500/40 dark:text-sky-300";
}

function tierLabel(tier: string): string {
  return (
    {
      tier_1_beat: "TIER-1 BEAT",
      tier_2_io: "TIER-2 IO",
      tier_3_command: "TIER-3 COMMAND",
    }[tier] ?? tier.toUpperCase()
  );
}

function ConsoleContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeView = searchParams.get("view"); // null | "vault" | "audit"

  const [officer, setOfficer] = useState<OfficerInfo | null>(null);
  const [currentThread, setCurrentThread] = useState<string>(() =>
    typeof crypto !== "undefined" ? crypto.randomUUID() : ""
  );
  const [resetSeq, setResetSeq] = useState(0);
  const [openCitation, setOpenCitation] = useState<CitationRef | null>(null);
  const [hitlPayload, setHitlPayload] = useState<HitlPayload | null>(null);
  const [agencyName, setAgencyName] = useState("Law Enforcement Agency");
  const [unitCode, setUnitCode] = useState("UNIT-01");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  // Vault state
  const [vaultDocs, setVaultDocs] = useState<VaultDoc[]>([]);
  const [vaultLoading, setVaultLoading] = useState(false);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadDocId, setUploadDocId] = useState("");
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadTier, setUploadTier] = useState("tier_1_beat");
  const [uploading, setUploading] = useState(false);
  const [vaultMsg, setVaultMsg] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);

  // Audit state
  const [auditLogs, setAuditLogs] = useState<AuditEntry[]>([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditFilter, setAuditFilter] = useState<"all" | "lookups" | "drafts" | "abstained">("all");

  const handleNewConsultation = useCallback(() => {
    setOpenCitation(null);
    setHitlPayload(null);
    setCurrentThread(crypto.randomUUID());
    setResetSeq((n) => n + 1);
    setMobileMenuOpen(false);
    router.push("/console");
  }, [router]);

  const handleSelectThread = useCallback(
    (id: string) => {
      setOpenCitation(null);
      setHitlPayload(null);
      setCurrentThread(id);
      setMobileMenuOpen(false);
      router.push("/console");
    },
    [router]
  );

  // Keyboard shortcut: Alt+N or Ctrl+K -> New Case Consultation
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey && e.key.toLowerCase() === "k") || (e.altKey && e.key.toLowerCase() === "n")) {
        e.preventDefault();
        handleNewConsultation();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleNewConsultation]);

  useEffect(() => {
    const stored = sessionStorage.getItem("officer");
    if (!stored) {
      router.push("/login");
      return;
    }
    setOfficer(JSON.parse(stored));

    fetch(`${API}/auth/me`, { credentials: "include" })
      .then((r) => {
        if (r.status === 401) {
          sessionStorage.clear();
          router.push("/login");
        }
      })
      .catch(() => {});

    fetch(`${API}/health`)
      .then((r) => r.json())
      .then((d) => {
        if (d.agency) setAgencyName(d.agency);
        if (d.unit) setUnitCode(d.unit);
      })
      .catch(() => {});
  }, [router]);

  const loadVault = useCallback(async () => {
    setVaultLoading(true);
    try {
      const r = await fetch(`${API}/docs/list`, { credentials: "include" });
      const data = await r.json();
      setVaultDocs(Array.isArray(data) ? data : []);
    } catch {
      setVaultDocs([]);
    } finally {
      setVaultLoading(false);
    }
  }, []);

  const loadAudit = useCallback(async () => {
    setAuditLoading(true);
    try {
      const r = await fetch(`${API}/audit/logs?page=1&page_size=50`, { credentials: "include" });
      const data = await r.json();
      setAuditLogs(Array.isArray(data.items) ? data.items : []);
    } catch {
      setAuditLogs([]);
    } finally {
      setAuditLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!officer) return;
    if (activeView === "vault" && officer.clearance_tier === "tier_3_command") {
      loadVault();
    } else if (activeView === "audit" && officer.clearance_tier === "tier_3_command") {
      loadAudit();
    }
  }, [activeView, officer, loadVault, loadAudit]);

  async function handleLogout() {
    const csrf = sessionStorage.getItem("csrf_token") ?? "";
    await fetch(`${API}/auth/logout`, {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": csrf },
    }).catch(() => {});
    sessionStorage.clear();
    router.push("/login");
  }

  function handleSelectedPdf(file: File | null) {
    if (!file) return;
    setUploadFile(file);
    if (!uploadDocId) {
      const cleanId = file.name
        .replace(/\.pdf$/i, "")
        .replace(/[^A-Za-z0-9_-]+/g, "_")
        .toUpperCase()
        .slice(0, 64);
      setUploadDocId(cleanId);
    }
    if (!uploadTitle) {
      setUploadTitle(file.name.replace(/\.pdf$/i, "").replace(/[_-]+/g, " "));
    }
  }

  async function handleUploadDocument(e: React.FormEvent) {
    e.preventDefault();
    if (!uploadFile || !uploadDocId.trim() || !uploadTitle.trim()) return;
    setUploading(true);
    setVaultMsg(null);

    const csrf = sessionStorage.getItem("csrf_token") ?? "";
    const fd = new FormData();
    fd.append("file", uploadFile);
    fd.append("doc_id", uploadDocId.trim());
    fd.append("doc_title", uploadTitle.trim());
    fd.append("clearance_tier", uploadTier);

    try {
      const res = await fetch(`${API}/docs/upload`, {
        method: "POST",
        credentials: "include",
        headers: { "X-CSRF-Token": csrf },
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) {
        setVaultMsg(`Upload failed: ${data.detail ?? res.statusText}`);
        return;
      }
      setVaultMsg(`Indexed ${data.chunks_indexed} chunks for ${data.doc_id}.`);
      setUploadFile(null);
      setUploadDocId("");
      setUploadTitle("");
      await loadVault();
    } catch {
      setVaultMsg("Network error while uploading PDF.");
    } finally {
      setUploading(false);
    }
  }

  const filteredAuditLogs = useMemo(() => {
    if (auditFilter === "all") return auditLogs;
    if (auditFilter === "abstained") return auditLogs.filter((l) => l.abstained);
    if (auditFilter === "drafts") return auditLogs.filter((l) => l.intent === "legal_draft" || l.hitl_status === "packet_exported");
    return auditLogs.filter((l) => l.intent === "statutory_lookup" || l.intent === "sop_checklist");
  }, [auditLogs, auditFilter]);

  const totalChunks = useMemo(
    () => vaultDocs.reduce((acc, d) => acc + (d.chunk_count || 0), 0),
    [vaultDocs]
  );
  const activeTiersCount = useMemo(
    () => new Set(vaultDocs.map((d) => d.clearance_tier)).size,
    [vaultDocs]
  );

  if (!officer) return null;

  const isTier3 = officer.clearance_tier === "tier_3_command";

  return (
    <div className="flex flex-col h-screen overflow-hidden bg-white text-zinc-950 dark:bg-[#0A0E14] dark:text-slate-100">
      {/* ── Top Command Header (56px) ── */}
      <header className="h-14 shrink-0 bg-white/95 backdrop-blur border-b border-zinc-200 dark:bg-[#0A0E14]/95 dark:border-[#1E293B] px-4 lg:px-5 flex items-center justify-between z-20">
        {/* Left */}
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            className="lg:hidden p-1.5 rounded-md border border-zinc-200 text-zinc-700 hover:bg-zinc-100 dark:border-[#1E293B] dark:text-slate-300 dark:hover:bg-[#172033]"
            aria-label="Toggle navigation"
          >
            <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="3" y1="6" x2="21" y2="6" />
              <line x1="3" y1="12" x2="21" y2="12" />
              <line x1="3" y1="18" x2="21" y2="18" />
            </svg>
          </button>

          <div className="w-7 h-7 rounded-md bg-zinc-950 text-white dark:bg-[#172033] dark:text-[#38BDF8] dark:border dark:border-[#38BDF8]/30 flex items-center justify-center shrink-0">
            <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              <path d="M12 8v7" />
              <path d="M9 11h6" />
            </svg>
          </div>
          <span className="font-semibold text-zinc-950 dark:text-slate-100 text-sm tracking-tight truncate">
            {agencyName}
          </span>
          <span className="hidden sm:inline-block h-4 w-px bg-zinc-200 dark:bg-[#1E293B]" />
          <span className="hidden sm:inline-flex items-center font-mono text-[11px] text-zinc-600 bg-zinc-100 border border-zinc-200 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-300 px-2 py-0.5 rounded">
            {unitCode}
          </span>
        </div>

        {/* Center */}
        <div className="hidden md:flex items-center">
          <span
            title="GGUF Quantized · Offline"
            className="inline-flex items-center gap-2 bg-zinc-950 text-zinc-100 text-[11px] font-mono px-3 py-1 rounded-full border border-zinc-800 dark:bg-emerald-950/50 dark:border dark:border-emerald-500/30 dark:text-emerald-400 cursor-default"
          >
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 dark:bg-emerald-400 animate-pulse" />
            AIR-GAPPED LOCAL CPU
          </span>
        </div>

        {/* Right */}
        <div className="flex items-center gap-2.5">
          <span className="hidden sm:inline-block font-mono text-xs text-zinc-600 dark:text-slate-300">
            {officer.service_id}
          </span>
          <span
            className={`text-[11px] font-semibold uppercase tracking-wider px-2.5 py-0.5 rounded border ${tierBadgeClass(
              officer.clearance_tier
            )}`}
          >
            {tierLabel(officer.clearance_tier)}
          </span>
          <ThemeToggle />
          <button
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-600 hover:text-zinc-950 border border-zinc-200 hover:border-zinc-400 bg-white hover:bg-zinc-50 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-300 dark:hover:bg-[#172033] px-2.5 py-1 rounded-md transition-all duration-150"
          >
            <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
              <polyline points="16 17 21 12 16 7" />
              <line x1="21" y1="12" x2="9" y2="12" />
            </svg>
            <span className="hidden sm:inline">Logout</span>
          </button>
        </div>
      </header>

      {/* ── 3-Pane Workspace ── */}
      <div className="flex flex-1 overflow-hidden relative">
        <Sidebar
          officer={officer}
          currentThread={currentThread}
          activeView={activeView}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
          onSelectThread={handleSelectThread}
          onNewThread={handleNewConsultation}
        />

        {/* Center View Router */}
        {activeView === "vault" && isTier3 ? (
          <main className="flex-1 overflow-y-auto bg-white dark:bg-[#0A0E14] p-6 lg:p-8">
            <div className="max-w-5xl mx-auto space-y-6">
              <div className="flex items-center justify-between border-b border-zinc-200 dark:border-[#1E293B] pb-4">
                <div>
                  <h1 className="text-lg font-semibold text-zinc-950 dark:text-slate-100 tracking-tight">Document Vault</h1>
                  <p className="text-xs text-zinc-500 dark:text-slate-400 mt-0.5">
                    Manage RBAC-tiered statutory PDFs and Standard Operating Procedures in the dual hybrid index.
                  </p>
                </div>
                <button
                  onClick={loadVault}
                  className="text-xs font-medium border border-zinc-200 hover:border-zinc-400 px-3 py-1.5 rounded-md bg-white hover:bg-zinc-50 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-200 dark:hover:bg-[#172033] transition-all duration-150"
                >
                  Refresh Index
                </button>
              </div>

              {/* 3-card KPI Summary */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="border border-zinc-200 rounded-lg p-4 bg-zinc-50/70 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-100">
                  <div className="text-[11px] font-medium text-zinc-500 dark:text-slate-400 uppercase tracking-wider">
                    Total Indexed Documents
                  </div>
                  <div className="text-2xl font-semibold text-zinc-950 dark:text-slate-100 font-mono tabular-nums mt-1">
                    {vaultDocs.length}
                  </div>
                </div>
                <div className="border border-zinc-200 rounded-lg p-4 bg-zinc-50/70 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-100">
                  <div className="text-[11px] font-medium text-zinc-500 dark:text-slate-400 uppercase tracking-wider">
                    Total Statutory Chunks
                  </div>
                  <div className="text-2xl font-semibold text-zinc-950 dark:text-slate-100 font-mono tabular-nums mt-1">
                    {totalChunks}
                  </div>
                </div>
                <div className="border border-zinc-200 rounded-lg p-4 bg-zinc-50/70 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-100">
                  <div className="text-[11px] font-medium text-zinc-500 dark:text-slate-400 uppercase tracking-wider">
                    Clearance Tiers Active
                  </div>
                  <div className="text-2xl font-semibold text-zinc-950 dark:text-slate-100 font-mono tabular-nums mt-1">
                    {activeTiersCount} / 3
                  </div>
                </div>
              </div>

              {/* Drag-and-Drop PDF Upload Zone */}
              <form
                onSubmit={handleUploadDocument}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragActive(false);
                  const f = e.dataTransfer.files?.[0] ?? null;
                  if (f && f.name.toLowerCase().endsWith(".pdf")) {
                    handleSelectedPdf(f);
                  }
                }}
                className={`border border-dashed rounded-xl p-5 transition-all duration-150 ${
                  dragActive
                    ? "border-zinc-950 bg-zinc-100 dark:border-[#38BDF8] dark:bg-[#151D2E]"
                    : "border-zinc-300 bg-zinc-50/50 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-100"
                }`}
              >
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-4">
                  <div>
                    <h2 className="text-sm font-semibold text-zinc-900 dark:text-slate-100">Upload &amp; Index Legal PDF</h2>
                    <p className="text-xs text-zinc-500 dark:text-slate-400 mt-0.5">
                      Drag and drop a statutory PDF here, or select a file to embed into BGE-small + FTS5.
                    </p>
                  </div>
                  <label className="cursor-pointer inline-flex items-center gap-2 text-xs font-medium border border-zinc-300 bg-white hover:bg-zinc-100 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-200 dark:hover:border-[#38BDF8]/50 px-3 py-1.5 rounded-md transition-colors">
                    <span>{uploadFile ? uploadFile.name : "Choose PDF File"}</span>
                    <input
                      type="file"
                      accept=".pdf,application/pdf"
                      className="hidden"
                      onChange={(e) => handleSelectedPdf(e.target.files?.[0] ?? null)}
                    />
                  </label>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                  <input
                    type="text"
                    value={uploadDocId}
                    onChange={(e) => setUploadDocId(e.target.value)}
                    placeholder="Document ID (e.g. SOP_03_TRAFFIC)"
                    required
                    className="border border-zinc-200 rounded-md px-3 py-2 text-xs font-mono bg-white dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-100 dark:placeholder:text-slate-500"
                  />
                  <input
                    type="text"
                    value={uploadTitle}
                    onChange={(e) => setUploadTitle(e.target.value)}
                    placeholder="Document Title"
                    required
                    className="border border-zinc-200 rounded-md px-3 py-2 text-xs bg-white dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-100 dark:placeholder:text-slate-500 md:col-span-1"
                  />
                  <select
                    value={uploadTier}
                    onChange={(e) => setUploadTier(e.target.value)}
                    className="border border-zinc-200 rounded-md px-3 py-2 text-xs font-mono bg-white dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-100"
                  >
                    <option value="tier_1_beat">tier_1_beat (All Officers)</option>
                    <option value="tier_2_io">tier_2_io (IO &amp; Command)</option>
                    <option value="tier_3_command">tier_3_command (Restricted)</option>
                  </select>
                  <button
                    type="submit"
                    disabled={uploading || !uploadFile}
                    className="bg-zinc-950 hover:bg-zinc-800 text-white text-xs font-semibold px-4 py-2 rounded-md dark:bg-[#0EA5E9] dark:text-slate-950 dark:font-semibold dark:hover:bg-[#38BDF8] transition-colors disabled:opacity-50"
                  >
                    {uploading ? "Indexing…" : "Upload & Index"}
                  </button>
                </div>
                {vaultMsg && (
                  <p className="text-xs font-mono text-zinc-800 mt-3 bg-white border border-zinc-200 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-200 rounded px-3 py-1.5">
                    {vaultMsg}
                  </p>
                )}
              </form>

              {/* Indexed Documents Table */}
              <div className="border border-zinc-200 rounded-xl overflow-hidden bg-white dark:bg-[#111622] dark:border-[#1E293B]">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-zinc-200 bg-zinc-50 text-[11px] font-semibold text-zinc-500 uppercase tracking-wider dark:bg-[#0D121B] dark:text-slate-400 dark:border-[#1E293B]">
                      <th className="py-3 px-4">Document ID</th>
                      <th className="py-3 px-4">Title</th>
                      <th className="py-3 px-4">Clearance</th>
                      <th className="py-3 px-4 text-right">Chunks</th>
                      <th className="py-3 px-4 text-right">Pages</th>
                      <th className="py-3 px-4 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-200 dark:divide-[#1E293B] text-xs">
                    {vaultLoading && (
                      <tr>
                        <td colSpan={6} className="py-8 text-center text-zinc-400 dark:text-slate-500">
                          Loading document index…
                        </td>
                      </tr>
                    )}
                    {!vaultLoading &&
                      vaultDocs.map((doc) => (
                        <tr key={doc.doc_id} className="hover:bg-zinc-50/70 dark:border-[#1E293B] dark:hover:bg-[#151D2E] dark:text-slate-200 transition-colors">
                          <td className="py-3 px-4 font-mono font-medium text-zinc-900 dark:text-slate-100">{doc.doc_id}</td>
                          <td className="py-3 px-4 text-zinc-700 dark:text-slate-300">{doc.doc_title}</td>
                          <td className="py-3 px-4">
                            <span
                              className={`inline-block font-mono text-[10px] uppercase px-2 py-0.5 rounded border ${tierBadgeClass(
                                doc.clearance_tier
                              )}`}
                            >
                              {doc.clearance_tier}
                            </span>
                          </td>
                          <td className="py-3 px-4 text-right font-mono tabular-nums text-zinc-700 dark:text-slate-300">
                            {doc.chunk_count}
                          </td>
                          <td className="py-3 px-4 text-right font-mono tabular-nums text-zinc-500 dark:text-slate-400">
                            {doc.page_range?.[0]}–{doc.page_range?.[1]}
                          </td>
                          <td className="py-3 px-4 text-right">
                            <button
                              onClick={() =>
                                setOpenCitation({
                                  doc_id: doc.doc_id,
                                  page_num: doc.page_range?.[0] || 1,
                                  tag: `[${doc.doc_id}:p${doc.page_range?.[0] || 1}]`,
                                })
                              }
                              className="text-xs font-medium border border-zinc-200 hover:border-zinc-400 px-2.5 py-1 rounded bg-white hover:bg-zinc-100 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-200 dark:hover:border-[#38BDF8]/50 dark:hover:text-[#38BDF8] transition-colors"
                            >
                              View PDF
                            </button>
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          </main>
        ) : activeView === "audit" && isTier3 ? (
          <main className="flex-1 overflow-y-auto bg-white dark:bg-[#0A0E14] p-6 lg:p-8">
            <div className="max-w-6xl mx-auto space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-zinc-200 dark:border-[#1E293B] pb-4">
                <div>
                  <h1 className="text-lg font-semibold text-zinc-950 dark:text-slate-100 tracking-tight">Audit Ledger</h1>
                  <p className="text-xs text-zinc-500 dark:text-slate-400 mt-0.5">
                    Immutable compliance log of statutory queries, HITL approvals, and packet exports.
                  </p>
                </div>
                <div className="flex items-center gap-2 flex-wrap">
                  {(
                    [
                      ["all", "All Events"],
                      ["lookups", "Lookups"],
                      ["drafts", "Drafts"],
                      ["abstained", "Abstained"],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      onClick={() => setAuditFilter(key)}
                      className={`text-xs font-medium px-3 py-1.5 rounded-md border transition-colors ${
                        auditFilter === key
                          ? "bg-zinc-950 text-white border-zinc-950 dark:bg-[#0EA5E9] dark:text-slate-950 dark:border-[#0EA5E9]"
                          : "bg-white text-zinc-700 border-zinc-200 hover:bg-zinc-50 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-300 dark:hover:bg-[#172033]"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                  <button
                    onClick={loadAudit}
                    className="text-xs font-medium border border-zinc-200 hover:border-zinc-400 px-3 py-1.5 rounded-md bg-white hover:bg-zinc-50 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-200 dark:hover:bg-[#172033] transition-colors"
                  >
                    Refresh
                  </button>
                </div>
              </div>

              <div className="border border-zinc-200 rounded-xl overflow-x-auto bg-white dark:bg-[#111622] dark:border-[#1E293B]">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-zinc-200 bg-zinc-50 text-[11px] font-semibold text-zinc-500 uppercase tracking-wider dark:bg-[#0D121B] dark:text-slate-400 dark:border-[#1E293B]">
                      <th className="py-3 px-4">Timestamp (UTC)</th>
                      <th className="py-3 px-4">Officer ID</th>
                      <th className="py-3 px-4">Unit</th>
                      <th className="py-3 px-4">Intent</th>
                      <th className="py-3 px-4">Citations</th>
                      <th className="py-3 px-4 text-right">Outcome</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-200 dark:divide-[#1E293B] text-xs">
                    {auditLoading && (
                      <tr>
                        <td colSpan={6} className="py-8 text-center text-zinc-400 dark:text-slate-500">
                          Loading audit ledger…
                        </td>
                      </tr>
                    )}
                    {!auditLoading &&
                      filteredAuditLogs.map((row) => {
                        let cites: string[] = [];
                        try {
                          cites = JSON.parse(row.verified_citations || "[]");
                        } catch {
                          cites = [];
                        }
                        const outcome = row.abstained
                          ? "ABSTAINED"
                          : row.hitl_status
                          ? row.hitl_status.toUpperCase()
                          : "ANSWERED";
                        return (
                          <tr key={row.id} className="hover:bg-zinc-50/70 dark:border-[#1E293B] dark:hover:bg-[#151D2E] dark:text-slate-200 transition-colors">
                            <td className="py-3 px-4 font-mono tabular-nums text-zinc-600 dark:text-slate-400 whitespace-nowrap">
                              {row.timestamp_utc}
                            </td>
                            <td className="py-3 px-4 font-mono font-medium text-zinc-900 dark:text-slate-100">
                              {row.service_id}
                            </td>
                            <td className="py-3 px-4 font-mono text-zinc-600 dark:text-slate-300">{row.unit_id}</td>
                            <td className="py-3 px-4 font-mono text-zinc-700 dark:text-slate-300">
                              {row.intent || "—"}
                            </td>
                            <td className="py-3 px-4 font-mono text-zinc-600 dark:text-slate-400 max-w-xs truncate">
                              {cites.length > 0 ? cites.join(", ") : "—"}
                            </td>
                            <td className="py-3 px-4 text-right">
                              <span
                                className={`inline-block font-mono text-[10px] px-2 py-0.5 rounded border ${
                                  row.abstained
                                    ? "bg-amber-50 text-amber-800 border-amber-200 dark:bg-rose-950/60 dark:border-rose-500/30 dark:text-rose-300"
                                    : "bg-zinc-100 text-zinc-900 border-zinc-200 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-300"
                                }`}
                              >
                                {outcome}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                  </tbody>
                </table>
              </div>
            </div>
          </main>
        ) : (
          <ChatWorkspace
            officer={officer}
            threadId={currentThread}
            resetSeq={resetSeq}
            onThreadChange={setCurrentThread}
            onCitationClick={setOpenCitation}
            onHitlRequired={setHitlPayload}
          />
        )}

        <CitationDrawer
          citation={openCitation}
          onClose={() => setOpenCitation(null)}
        />
      </div>

      {/* ── HITL Review Workbench Modal ── */}
      {hitlPayload && (
        <HitlReviewModal
          payload={hitlPayload}
          officer={officer}
          onCitationClick={setOpenCitation}
          onClose={() => setHitlPayload(null)}
        />
      )}
    </div>
  );
}

export default function ConsolePage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-white" />}>
      <ConsoleContent />
    </Suspense>
  );
}
