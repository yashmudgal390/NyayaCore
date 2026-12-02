"use client";

import { useEffect, useState } from "react";
import type { CitationRef } from "@/app/console/page";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

interface Props {
  citation: CitationRef | null;
  onClose: () => void;
}

export default function CitationDrawer({ citation, onClose }: Props) {
  const isOpen = citation !== null;
  const [excerpt, setExcerpt] = useState<string>("");
  const [docTitle, setDocTitle] = useState<string>("");
  const [loadingExcerpt, setLoadingExcerpt] = useState(false);
  const [copiedClause, setCopiedClause] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(true);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isOpen) onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen, onClose]);

  useEffect(() => {
    if (!citation) return;
    let cancelled = false;
    setLoadingExcerpt(true);
    setPdfLoading(true);
    setExcerpt("");
    setDocTitle("");

    fetch(`${API}/docs/chunk/${encodeURIComponent(citation.doc_id)}/${citation.page_num}`, {
      credentials: "include",
    })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (cancelled || !data) return;
        setExcerpt(data.excerpt || "");
        setDocTitle(data.doc_title || "");
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoadingExcerpt(false);
      });

    return () => {
      cancelled = true;
    };
  }, [citation]);

  async function handleCopyClause() {
    if (!excerpt) return;
    await navigator.clipboard.writeText(excerpt).catch(() => {});
    setCopiedClause(true);
    setTimeout(() => setCopiedClause(false), 1800);
  }

  return (
    <aside
      className={`shrink-0 border-l border-zinc-200 bg-white dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-100 shadow-xl flex flex-col transition-all duration-150 overflow-hidden ${
        isOpen ? "w-[460px]" : "w-0 border-l-0"
      }`}
    >
      {citation && (
        <>
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-3 border-b border-zinc-200 bg-white dark:bg-[#111622] dark:border-[#1E293B] shrink-0">
            <div className="flex items-center gap-2 min-w-0">
              <span className="font-mono text-xs font-semibold bg-zinc-950 text-white dark:bg-[#0D121B] dark:border dark:border-[#38BDF8]/40 dark:text-[#38BDF8] px-2 py-0.5 rounded truncate">
                {citation.doc_id}
              </span>
              <span className="font-mono text-[11px] tabular-nums bg-zinc-100 border border-zinc-200 text-zinc-700 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-300 px-2 py-0.5 rounded shrink-0">
                Page {citation.page_num}
              </span>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              <a
                href={`${API}/docs/pdf/${citation.doc_id}#page=${citation.page_num}`}
                target="_blank"
                rel="noopener noreferrer"
                title="Open PDF in New Tab"
                className="p-1.5 rounded-md border border-zinc-200 text-zinc-600 hover:text-zinc-950 hover:bg-zinc-100 dark:border-[#1E293B] dark:bg-[#0D121B] dark:text-slate-300 dark:hover:text-[#38BDF8] dark:hover:border-[#38BDF8]/50 transition-colors"
              >
                <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                  <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
                  <polyline points="15 3 21 3 21 9" />
                  <line x1="10" y1="14" x2="21" y2="3" />
                </svg>
              </a>
              <button
                onClick={onClose}
                className="inline-flex items-center gap-1 text-[11px] font-mono text-zinc-500 hover:text-zinc-950 border border-zinc-200 hover:border-zinc-400 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-300 dark:hover:text-white px-2 py-1 rounded-md transition-colors"
                aria-label="Close citation drawer"
              >
                <span>Close</span>
                <span className="text-zinc-400 dark:text-slate-500">(Esc)</span>
              </button>
            </div>
          </div>

          {/* Highlighted Statutory Excerpt Card */}
          <div className="p-3.5 border-b border-zinc-200 bg-white dark:bg-[#111622] dark:border-[#1E293B] shrink-0">
            <div className="bg-zinc-50 border border-zinc-200 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-200 rounded-lg p-3.5">
              <div className="flex items-center justify-between gap-2 mb-2">
                <span className="text-[10px] font-semibold text-zinc-500 dark:text-slate-400 uppercase tracking-wider truncate">
                  {docTitle || "Matched Statutory Excerpt"}
                </span>
                <button
                  onClick={handleCopyClause}
                  disabled={!excerpt}
                  className="text-[11px] font-medium text-zinc-700 hover:text-zinc-950 border border-zinc-200 bg-white hover:bg-zinc-100 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-300 dark:hover:text-[#38BDF8] px-2 py-0.5 rounded transition-colors disabled:opacity-40 shrink-0"
                >
                  {copiedClause ? "Copied ✓" : "Copy Clause"}
                </button>
              </div>
              {loadingExcerpt ? (
                <div className="space-y-1.5 animate-pulse">
                  <div className="h-3 bg-zinc-200 dark:bg-[#1E293B] rounded w-5/6" />
                  <div className="h-3 bg-zinc-200 dark:bg-[#1E293B] rounded w-full" />
                  <div className="h-3 bg-zinc-200 dark:bg-[#1E293B] rounded w-2/3" />
                </div>
              ) : excerpt ? (
                <p className="text-xs text-zinc-700 dark:text-slate-200 leading-relaxed max-h-32 overflow-y-auto whitespace-pre-wrap">
                  {excerpt}
                </p>
              ) : (
                <p className="text-xs text-zinc-400 dark:text-slate-500">
                  Previewing PDF page {citation.page_num} below.
                </p>
              )}
            </div>
          </div>

          {/* Embedded PDF Viewer */}
          <div className="flex-1 overflow-hidden relative bg-zinc-100 dark:bg-[#0A0E14]">
            {pdfLoading && (
              <div className="absolute inset-0 flex flex-col items-center justify-center bg-zinc-50 dark:bg-[#0A0E14] z-10 pointer-events-none">
                <div className="w-6 h-6 border-2 border-zinc-300 border-t-zinc-900 dark:border-[#1E293B] dark:border-t-[#38BDF8] rounded-full animate-spin mb-2" />
                <span className="text-xs font-mono text-zinc-500 dark:text-slate-400">Loading PDF…</span>
              </div>
            )}
            <iframe
              key={`${citation.doc_id}-${citation.page_num}`}
              src={`${API}/docs/pdf/${citation.doc_id}#page=${citation.page_num}`}
              onLoad={() => setPdfLoading(false)}
              className="w-full h-full border-0"
              title={`${citation.doc_id} page ${citation.page_num}`}
            />
          </div>
        </>
      )}
    </aside>
  );
}
