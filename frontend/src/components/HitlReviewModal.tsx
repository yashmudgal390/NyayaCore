"use client";

import { useState } from "react";
import type { CitationRef, HitlPayload, OfficerInfo } from "@/app/console/page";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

interface Props {
  payload: HitlPayload;
  officer: OfficerInfo;
  onCitationClick?: (ref: CitationRef) => void;
  onClose: () => void;
}

export default function HitlReviewModal({
  payload,
  officer,
  onCitationClick,
  onClose,
}: Props) {
  const [editedText, setEditedText] = useState(payload.draft);
  const [firRef, setFirRef] = useState("");
  const [suspectName, setSuspectName] = useState("");
  const [appearanceDateTime, setAppearanceDateTime] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [exportingPacket, setExportingPacket] = useState(false);
  const [result, setResult] = useState<{ status: string; exported_path?: string } | null>(null);
  const [error, setError] = useState("");

  const canApprove =
    officer.clearance_tier === "tier_2_io" || officer.clearance_tier === "tier_3_command";

  function applyParticularsToDraft() {
    let next = editedText;
    if (firRef.trim()) {
      next = next.replace(/\[FIR Reference[^\]]*\]/gi, firRef.trim());
    }
    if (suspectName.trim()) {
      next = next.replace(/\[(?:Suspect|Recipient)[^\]]*Name[^\]]*\]/gi, suspectName.trim());
    }
    if (appearanceDateTime.trim()) {
      next = next.replace(/\[DATE\/TIME\]/gi, appearanceDateTime.trim());
    }
    setEditedText(next);
  }

  async function handleDecision(decision: "approved" | "rejected") {
    setSubmitting(true);
    setError("");
    const csrf = sessionStorage.getItem("csrf_token") ?? "";
    try {
      const res = await fetch(`${API}/chat/approve`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({
          thread_id: payload.thread_id,
          status: decision,
          edited_text: decision === "approved" ? editedText : undefined,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail ?? "Request failed.");
        return;
      }
      setResult({ status: decision, exported_path: data.exported_path });
    } catch {
      setError("Network error. Backend may be unavailable.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleExportPacket() {
    setExportingPacket(true);
    setError("");
    const csrf = sessionStorage.getItem("csrf_token") ?? "";
    try {
      const res = await fetch(`${API}/chat/export-packet`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({
          thread_id: payload.thread_id,
          fir_ref: firRef.trim() || null,
          suspect_name: suspectName.trim() || null,
          edited_draft: editedText,
        }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        setError(errData.detail ?? "Failed to export investigation packet.");
        return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `Investigation_Packet_${payload.thread_id}.zip`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch {
      setError("Network error while exporting investigation packet.");
    } finally {
      setExportingPacket(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 dark:bg-black/70 backdrop-blur-xs p-4">
      <div className="bg-white dark:bg-[#111622] rounded-xl shadow-2xl w-full max-w-5xl h-[85vh] flex flex-col border border-zinc-200 dark:border-[#1E293B] overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-3.5 border-b border-zinc-200 bg-white dark:bg-[#111622] dark:border-[#1E293B] shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <span className="font-mono text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 dark:bg-amber-950/50 dark:border-amber-500/40 dark:text-amber-300 shrink-0">
              HITL Review Required
            </span>
            <h2 className="text-sm font-semibold text-zinc-950 dark:text-slate-100 truncate">
              Legal Draft Workbench
            </h2>
            <span className="hidden sm:inline font-mono text-xs text-zinc-400 dark:text-slate-500">
              Thread {payload.thread_id.slice(0, 8)}
            </span>
          </div>
          {!result && (
            <button
              onClick={onClose}
              className="text-xs font-mono text-zinc-500 hover:text-zinc-950 border border-zinc-200 hover:border-zinc-400 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-300 dark:hover:text-white px-2.5 py-1 rounded-md transition-colors"
            >
              Close
            </button>
          )}
        </div>

        {result ? (
          <div className="flex-1 flex flex-col items-center justify-center p-10 text-center bg-white dark:bg-[#111622]">
            {result.status === "approved" ? (
              <>
                <div className="w-11 h-11 rounded-full bg-zinc-950 text-white dark:bg-emerald-500 dark:text-slate-950 flex items-center justify-center mb-4">
                  <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <polyline points="20 6 9 17 4 12" />
                  </svg>
                </div>
                <p className="text-base font-semibold text-zinc-950 dark:text-slate-100">Draft Approved &amp; Exported</p>
                {result.exported_path && (
                  <p className="text-xs font-mono text-zinc-600 mt-2 bg-zinc-100 border border-zinc-200 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-300 px-3 py-2 rounded-md break-all max-w-xl">
                    {result.exported_path}
                  </p>
                )}
                <button
                  onClick={onClose}
                  className="mt-6 bg-zinc-950 text-white text-xs font-semibold px-6 py-2 rounded-md hover:bg-zinc-800 dark:bg-[#0EA5E9] dark:text-slate-950 dark:hover:bg-[#38BDF8] transition-colors"
                >
                  Return to Console
                </button>
              </>
            ) : (
              <>
                <div className="w-11 h-11 rounded-full bg-zinc-100 border border-zinc-300 text-zinc-700 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-300 flex items-center justify-center mb-4">
                  <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <line x1="18" y1="6" x2="6" y2="18" />
                    <line x1="6" y1="6" x2="18" y2="18" />
                  </svg>
                </div>
                <p className="text-base font-semibold text-zinc-950 dark:text-slate-100">Draft Rejected</p>
                <p className="text-xs text-zinc-500 dark:text-slate-400 mt-1">
                  The draft was discarded and no statutory document was exported.
                </p>
                <button
                  onClick={onClose}
                  className="mt-6 border border-zinc-300 text-zinc-800 text-xs font-semibold px-6 py-2 rounded-md hover:bg-zinc-50 dark:border-[#1E293B] dark:bg-[#0D121B] dark:text-slate-200 dark:hover:bg-[#172033] transition-colors"
                >
                  Return to Console
                </button>
              </>
            )}
          </div>
        ) : (
          <>
            {/* Split-pane body */}
            <div className="flex flex-1 overflow-hidden">
              {/* Left Column (340px) */}
              <div className="w-[340px] shrink-0 bg-zinc-50 border-r border-zinc-200 dark:bg-[#0D121B] dark:border-[#1E293B] overflow-y-auto p-4 space-y-5">
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <h3 className="text-[11px] font-semibold text-zinc-600 dark:text-slate-400 uppercase tracking-wider">
                      Case Particulars
                    </h3>
                    <button
                      type="button"
                      onClick={applyParticularsToDraft}
                      className="text-[11px] font-medium text-zinc-700 hover:text-zinc-950 dark:text-[#38BDF8] dark:hover:underline underline"
                    >
                      Apply to Draft
                    </button>
                  </div>
                  <div className="space-y-2.5">
                    <div>
                      <label className="block text-[11px] text-zinc-500 dark:text-slate-400 mb-1">FIR / Case No.</label>
                      <input
                        type="text"
                        value={firRef}
                        onChange={(e) => setFirRef(e.target.value)}
                        placeholder="e.g. FIR-2026-105"
                        className="w-full border border-zinc-200 rounded-md px-2.5 py-1.5 text-xs font-mono bg-white dark:bg-[#0A0E14] dark:border-[#1E293B] dark:text-slate-100 dark:placeholder:text-slate-500"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] text-zinc-500 dark:text-slate-400 mb-1">
                        Suspect / Recipient Name
                      </label>
                      <input
                        type="text"
                        value={suspectName}
                        onChange={(e) => setSuspectName(e.target.value)}
                        placeholder="Full name for notice & packet"
                        className="w-full border border-zinc-200 rounded-md px-2.5 py-1.5 text-xs bg-white dark:bg-[#0A0E14] dark:border-[#1E293B] dark:text-slate-100 dark:placeholder:text-slate-500"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] text-zinc-500 dark:text-slate-400 mb-1">
                        Appearance Date &amp; Time
                      </label>
                      <input
                        type="text"
                        value={appearanceDateTime}
                        onChange={(e) => setAppearanceDateTime(e.target.value)}
                        placeholder="e.g. 10 Dec 2026 at 11:00 AM"
                        className="w-full border border-zinc-200 rounded-md px-2.5 py-1.5 text-xs bg-white dark:bg-[#0A0E14] dark:border-[#1E293B] dark:text-slate-100 dark:placeholder:text-slate-500"
                      />
                    </div>
                  </div>
                </div>

                {/* Verified Citations Checklist */}
                <div className="pt-4 border-t border-zinc-200 dark:border-[#1E293B]">
                  <h3 className="text-[11px] font-semibold text-zinc-600 dark:text-slate-400 uppercase tracking-wider mb-2.5">
                    Verified Citations ({payload.citations.length})
                  </h3>

                  {payload.citations.length === 0 ? (
                    <div className="p-3 bg-amber-50 border border-amber-200 dark:bg-amber-950/40 dark:border-amber-500/40 dark:text-amber-300 rounded-md text-xs text-amber-800">
                      Zero verified citations attached. Verify statutory grounds manually before approval.
                    </div>
                  ) : (
                    <div className="space-y-1.5">
                      {payload.citations.map((c, i) => {
                        const m = c.match(/\[(?:DOC_ID:)?([A-Za-z0-9_-]+):p(\d+)\]/);
                        return (
                          <button
                            key={i}
                            type="button"
                            onClick={() =>
                              m &&
                              onCitationClick?.({
                                doc_id: m[1],
                                page_num: parseInt(m[2], 10),
                                tag: c,
                              })
                            }
                            className="w-full flex items-center justify-between gap-2 text-left bg-white border border-zinc-200 hover:border-zinc-400 dark:bg-[#111622] dark:border-[#1E293B] dark:hover:border-[#38BDF8]/50 rounded-md px-3 py-2 transition-colors"
                          >
                            <div className="min-w-0">
                              <p className="font-mono text-xs text-zinc-900 dark:text-[#38BDF8] truncate">{c}</p>
                              {m && (
                                <p className="font-mono text-[10px] text-zinc-500 dark:text-slate-400 tabular-nums mt-0.5">
                                  {m[1]} · Page {m[2]}
                                </p>
                              )}
                            </div>
                            <span className="w-2 h-2 rounded-full bg-emerald-500 shrink-0" />
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>

              {/* Right Column: Legal Document Sheet */}
              <div className="flex-1 flex flex-col bg-zinc-100/70 dark:bg-[#111622] p-4 sm:p-6 overflow-hidden">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[11px] font-semibold text-zinc-500 dark:text-slate-400 uppercase tracking-wider">
                    Official Legal Document Sheet (Editable)
                  </span>
                  <span className="text-[11px] font-mono tabular-nums text-zinc-400 dark:text-slate-500">
                    {editedText.length} chars
                  </span>
                </div>
                <textarea
                  value={editedText}
                  onChange={(e) => setEditedText(e.target.value)}
                  className="flex-1 w-full bg-white border border-zinc-200 rounded-lg p-6 font-mono text-sm leading-relaxed text-zinc-900 dark:bg-[#0A0E14] dark:text-slate-100 dark:border-[#1E293B] resize-none shadow-2xs focus:border-zinc-900 dark:focus:border-[#38BDF8]"
                  placeholder="Legal notice draft…"
                />
                {error && (
                  <div className="mt-2 text-xs text-zinc-900 bg-zinc-100 border border-zinc-300 border-l-2 border-l-zinc-950 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-500/40 dark:border-l-rose-400 rounded px-3 py-2">
                    {error}
                  </div>
                )}
              </div>
            </div>

            {/* Footer Action Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-3.5 border-t border-zinc-200 bg-white dark:bg-[#111622] dark:border-[#1E293B] shrink-0">
              <button
                type="button"
                onClick={() => handleDecision("rejected")}
                disabled={submitting || exportingPacket}
                className="border border-zinc-300 text-zinc-700 hover:bg-zinc-50 hover:text-zinc-950 dark:border-[#1E293B] dark:bg-[#0D121B] dark:text-slate-300 dark:hover:bg-[#172033] text-xs font-semibold px-4 py-2 rounded-md transition-colors disabled:opacity-50"
              >
                Reject Draft
              </button>

              {canApprove ? (
                <div className="flex items-center gap-2.5 flex-wrap">
                  <button
                    type="button"
                    onClick={handleExportPacket}
                    disabled={submitting || exportingPacket || !editedText.trim()}
                    className="border border-zinc-300 bg-white hover:bg-zinc-100 text-zinc-900 dark:bg-[#172033] dark:border-[#38BDF8]/40 dark:text-[#38BDF8] dark:hover:bg-[#38BDF8]/15 text-xs font-semibold px-4 py-2 rounded-md transition-colors disabled:opacity-50"
                  >
                    {exportingPacket ? "Bundling Packet…" : "Export Full Investigation Packet (.ZIP)"}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDecision("approved")}
                    disabled={submitting || exportingPacket || !editedText.trim()}
                    className="bg-zinc-950 hover:bg-zinc-800 text-white dark:bg-emerald-500 dark:text-slate-950 dark:font-semibold dark:hover:bg-emerald-400 text-xs font-semibold px-5 py-2 rounded-md transition-colors disabled:opacity-50"
                  >
                    {submitting ? "Processing…" : "Approve & Export .DOCX"}
                  </button>
                </div>
              ) : (
                <span className="text-xs font-mono text-zinc-500 bg-zinc-100 border border-zinc-200 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-400 px-3 py-1.5 rounded-md">
                  Tier-2 IO or above required for approval &amp; export
                </span>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
