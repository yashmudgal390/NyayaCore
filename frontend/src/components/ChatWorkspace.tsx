"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { OfficerInfo, CitationRef, HitlPayload } from "@/app/console/page";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";
const CITATION_RE = /\[(?:DOC_ID:)?([A-Za-z0-9_-]+):p(\d+)\]/g;

interface Message {
  role: "user" | "assistant";
  content: string;
  citations?: string[];
  abstained?: boolean;
  intent?: string;
  is_hinglish?: boolean;
  streaming?: boolean;
}

interface Props {
  officer: OfficerInfo;
  threadId: string | null;
  resetSeq?: number;
  onThreadChange: (id: string) => void;
  onCitationClick: (ref: CitationRef) => void;
  onHitlRequired: (payload: HitlPayload) => void;
}

const STARTER_SCENARIOS = [
  {
    title: "IPC → BNS Snatching Crosswalk",
    subtitle: "Hinglish field query",
    query: "Bike se mobile snatching hui hai, IPC 356 ki jagah ab kaunsa BNS section lagega aur kya punishment hai?",
  },
  {
    title: "Section 35(3) BNSS Appearance Notice",
    subtitle: "Legal draft workflow",
    query: "Chori ke case mein suspect ko BNSS 35(3) ka notice draft karo.",
  },
  {
    title: "Cyber Fraud Bank Freeze SOP",
    subtitle: "Procedural checklist",
    query: "Online UPI fraud se paise kat gaye hain, bank account freeze karne ka SOP checklist batao.",
  },
  {
    title: "Section 63 BSA Digital Evidence Certificate",
    subtitle: "Electronic record rules",
    query: "What are the Part A and Part B requirements for a Section 63(4) BSA electronic evidence certificate?",
  },
];

function formatIntentPill(msg: Message): string {
  if (msg.abstained || msg.content.toLowerCase().includes("insufficient information")) {
    return "ABSTAINED";
  }
  if (msg.intent === "legal_draft") return "LEGAL DRAFT";
  if (msg.intent === "sop_checklist") return "SOP CHECKLIST";
  return "STATUTORY LOOKUP";
}

function parseCitationBadge(tag: string): CitationRef | null {
  const m = tag.match(/\[(?:DOC_ID:)?([A-Za-z0-9_-]+):p(\d+)\]/);
  if (!m) return null;
  return { doc_id: m[1], page_num: parseInt(m[2], 10), tag };
}

function renderContent(
  text: string,
  onCitationClick: (ref: CitationRef) => void
): React.ReactNode[] {
  const parts: React.ReactNode[] = [];
  const boldRe = /\*\*([^*]+)\*\*/g;
  let lastBoldIdx = 0;
  let boldMatch: RegExpExecArray | null;

  const parseCitations = (subText: string, isBold: boolean, keyPrefix: string): React.ReactNode[] => {
    const nodes: React.ReactNode[] = [];
    let lastCiteIdx = 0;
    let citeMatch: RegExpExecArray | null;
    const re = new RegExp(CITATION_RE.source, "g");

    while ((citeMatch = re.exec(subText)) !== null) {
      if (citeMatch.index > lastCiteIdx) {
        const seg = subText.slice(lastCiteIdx, citeMatch.index);
        nodes.push(isBold ? <strong key={`${keyPrefix}-b-${lastCiteIdx}`}>{seg}</strong> : seg);
      }
      const [full, docId, pageStr] = citeMatch;
      nodes.push(
        <button
          key={`${keyPrefix}-cite-${docId}-${pageStr}-${citeMatch.index}`}
          className="citation-badge mx-0.5"
          onClick={() =>
            onCitationClick({ doc_id: docId, page_num: parseInt(pageStr, 10), tag: full })
          }
          title={`Open source: ${docId} page ${pageStr}`}
        >
          {full}
        </button>
      );
      lastCiteIdx = citeMatch.index + full.length;
    }

    if (lastCiteIdx < subText.length) {
      const seg = subText.slice(lastCiteIdx);
      nodes.push(isBold ? <strong key={`${keyPrefix}-b-end`}>{seg}</strong> : seg);
    }
    return nodes;
  };

  while ((boldMatch = boldRe.exec(text)) !== null) {
    if (boldMatch.index > lastBoldIdx) {
      const normalText = text.slice(lastBoldIdx, boldMatch.index);
      parts.push(...parseCitations(normalText, false, `norm-${lastBoldIdx}`));
    }
    parts.push(...parseCitations(boldMatch[1], true, `bold-${boldMatch.index}`));
    lastBoldIdx = boldMatch.index + boldMatch[0].length;
  }

  if (lastBoldIdx < text.length) {
    parts.push(...parseCitations(text.slice(lastBoldIdx), false, "norm-end"));
  }

  return parts;
}

export default function ChatWorkspace({
  officer,
  threadId,
  resetSeq = 0,
  onThreadChange,
  onCitationClick,
  onHitlRequired,
}: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [query, setQuery] = useState("");
  const [caseRef, setCaseRef] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [recording, setRecording] = useState(false);
  const [recordingSec, setRecordingSec] = useState(0);
  const [transcribing, setTranscribing] = useState(false);
  const [exportingRedacted, setExportingRedacted] = useState(false);
  const [copiedMsgIdx, setCopiedMsgIdx] = useState<number | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const skipLoadForThreadRef = useRef<string | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);

  const showToast = useCallback((msg: string) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg((prev) => (prev === msg ? null : prev)), 4500);
  }, []);

  // Recording timer
  useEffect(() => {
    if (!recording) {
      setRecordingSec(0);
      return;
    }
    const timer = setInterval(() => setRecordingSec((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [recording]);

  // Auto-expand textarea
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [query]);

  // Clear workspace on "+ New Case Consultation"
  useEffect(() => {
    if (resetSeq === 0) return;
    setMessages([]);
    setCaseRef("");
    setQuery("");
  }, [resetSeq]);

  // Load thread history
  useEffect(() => {
    if (!threadId) return;
    if (skipLoadForThreadRef.current === threadId) {
      skipLoadForThreadRef.current = null;
      return;
    }
    let cancelled = false;
    fetch(`${API}/chat/threads/${encodeURIComponent(threadId)}`, {
      credentials: "include",
    })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (cancelled || !data) return;
        setMessages(Array.isArray(data.messages) ? data.messages : []);
        setCaseRef("");
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [threadId]);

  // Quick-intent presets from Sidebar
  useEffect(() => {
    const handler = (e: Event) => {
      setQuery((e as CustomEvent<string>).detail);
      textareaRef.current?.focus();
    };
    window.addEventListener("nyayacore:preset", handler);
    return () => window.removeEventListener("nyayacore:preset", handler);
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendQuery = useCallback(
    async (overrideQuery?: string) => {
      const textToSend = (overrideQuery ?? query).trim();
      if (!textToSend || streaming) return;
      if (!overrideQuery) setQuery("");

      setMessages((prev) => [...prev, { role: "user", content: textToSend }]);
      setStreaming(true);
      setMessages((prev) => [...prev, { role: "assistant", content: "", streaming: true }]);

      const csrf = sessionStorage.getItem("csrf_token") ?? "";
      let buffer = "";

      try {
        const res = await fetch(`${API}/chat/stream`, {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
          body: JSON.stringify({
            query: textToSend,
            thread_id: threadId,
            case_ref: caseRef || null,
          }),
        });

        if (res.status === 401 || res.status === 403) {
          let detail = "Session expired or unauthorized. Please log in again.";
          try {
            const errJson = await res.json();
            if (errJson?.detail) detail = errJson.detail;
          } catch {}
          if (res.status === 401) {
            sessionStorage.clear();
            window.location.href = "/login";
            return;
          }
          throw new Error(detail);
        }
        if (!res.ok || !res.body) {
          throw new Error(`Server returned HTTP ${res.status}`);
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let sseBuffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          sseBuffer += decoder.decode(value, { stream: true });
          const events = sseBuffer.split("\n\n");
          sseBuffer = events.pop() ?? "";

          for (const rawEvent of events) {
            for (const line of rawEvent.split("\n")) {
              if (!line.startsWith("data: ")) continue;
              const json = line.slice(6).trim();
              if (!json) continue;

              try {
                const event = JSON.parse(json);

                if (event.type === "token") {
                  buffer += event.data;
                  setMessages((prev) => {
                    const updated = [...prev];
                    updated[updated.length - 1] = {
                      role: "assistant",
                      content: buffer,
                      streaming: true,
                    };
                    return updated;
                  });
                } else if (event.type === "done") {
                  if (event.thread_id && event.thread_id !== threadId) {
                    skipLoadForThreadRef.current = event.thread_id;
                    onThreadChange(event.thread_id);
                  }
                  window.dispatchEvent(new CustomEvent("nyayacore:threads-updated"));
                  setMessages((prev) => {
                    const updated = [...prev];
                    updated[updated.length - 1] = {
                      role: "assistant",
                      content: buffer,
                      citations: event.citations ?? [],
                      abstained: event.abstained ?? false,
                      intent: event.intent ?? "",
                      is_hinglish: Boolean(event.is_hinglish),
                      streaming: false,
                    };
                    return updated;
                  });
                } else if (event.type === "hitl_required") {
                  if (event.thread_id && event.thread_id !== threadId) {
                    skipLoadForThreadRef.current = event.thread_id;
                    onThreadChange(event.thread_id);
                  }
                  window.dispatchEvent(new CustomEvent("nyayacore:threads-updated"));
                  onHitlRequired({
                    draft: event.draft,
                    citations: event.citations,
                    thread_id: event.thread_id,
                  });
                  setMessages((prev) => {
                    const updated = [...prev];
                    updated[updated.length - 1] = {
                      role: "assistant",
                      content: buffer || "Draft prepared and opened in Legal Draft Workbench.",
                      citations: event.citations ?? [],
                      intent: "legal_draft",
                      streaming: false,
                    };
                    return updated;
                  });
                } else if (event.type === "error") {
                  setMessages((prev) => {
                    const updated = [...prev];
                    updated[updated.length - 1] = {
                      role: "assistant",
                      content: `Error: ${event.detail}`,
                      streaming: false,
                    };
                    return updated;
                  });
                }
              } catch {}
            }
          }
        }
      } catch (err) {
        const msg =
          err instanceof Error ? err.message : "Connection error. Ensure the backend is running.";
        setMessages((prev) => {
          const updated = [...prev];
          updated[updated.length - 1] = {
            role: "assistant",
            content: msg,
            streaming: false,
          };
          return updated;
        });
      } finally {
        setStreaming(false);
      }
    },
    [query, streaming, threadId, caseRef, onThreadChange, onHitlRequired]
  );

  const toggleVoiceDictation = useCallback(async () => {
    if (transcribing || streaming) return;

    if (recording && mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
      setRecording(false);
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);
      audioChunksRef.current = [];

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };

      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const audioBlob = new Blob(audioChunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        if (audioBlob.size === 0) return;

        setTranscribing(true);
        const csrf = sessionStorage.getItem("csrf_token") ?? "";
        const fd = new FormData();
        fd.append("file", audioBlob, "dictation.webm");

        try {
          const res = await fetch(`${API}/voice/transcribe`, {
            method: "POST",
            credentials: "include",
            headers: { "X-CSRF-Token": csrf },
            body: fd,
          });
          if (!res.ok) {
            const errJson = await res.json().catch(() => ({}));
            showToast(`Voice error: ${errJson.detail ?? res.statusText}`);
            return;
          }
          const data = await res.json();
          const transcript = (data.transcript ?? "").trim();
          if (transcript) {
            setQuery((prev) => (prev.trim() ? `${prev.trim()} ${transcript}` : transcript));
            textareaRef.current?.focus();
          } else {
            showToast("No speech detected in recording.");
          }
        } catch {
          showToast("Voice transcription failed. Ensure backend is running.");
        } finally {
          setTranscribing(false);
        }
      };

      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      showToast("Microphone access denied or unavailable.");
    }
  }, [recording, transcribing, streaming, showToast]);

  const handleExportRedacted = useCallback(async () => {
    if (!threadId || exportingRedacted) return;
    setExportingRedacted(true);
    try {
      const res = await fetch(
        `${API}/chat/threads/${encodeURIComponent(threadId)}/export-anonymized`,
        { credentials: "include" }
      );
      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}));
        showToast(`Redacted export failed: ${errJson.detail ?? res.statusText}`);
        return;
      }
      const data = await res.json();
      const mdContent = data.sanitized_transcript ?? "";
      const summary: Record<string, number> = data.redaction_summary ?? {};
      const totalMasked = Object.values(summary).reduce((acc, n) => acc + (Number(n) || 0), 0);

      const blob = new Blob([mdContent], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `CaseStudy_Anonymized_${threadId}.md`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);

      showToast(
        `Exported anonymized case study (${totalMasked} PII token${totalMasked === 1 ? "" : "s"} masked).`
      );
    } catch {
      showToast("Failed to export redacted case study.");
    } finally {
      setExportingRedacted(false);
    }
  }, [threadId, exportingRedacted, showToast]);

  const canExportRedacted = officer.clearance_tier !== "tier_1_beat" && Boolean(threadId);

  return (
    <main className="flex-1 flex flex-col overflow-hidden bg-white dark:bg-[#0A0E14] relative">
      {/* Toast Notification */}
      {toastMsg && (
        <div className="absolute top-4 right-6 z-40 bg-zinc-950 text-white text-xs font-mono px-3.5 py-2 rounded-md shadow-lg border border-zinc-800 dark:bg-[#111622] dark:border-[#38BDF8]/40 dark:text-[#38BDF8]">
          {toastMsg}
        </div>
      )}

      {/* Messages Canvas */}
      <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-6">
        <div className="max-w-3xl mx-auto space-y-6">
          {messages.length === 0 && (
            <div className="pt-8 pb-4 flex flex-col items-center text-center">
              <div className="w-12 h-12 rounded-xl border border-zinc-200 bg-zinc-50 dark:bg-[#172033] dark:text-[#38BDF8] dark:border dark:border-[#38BDF8]/30 flex items-center justify-center mb-4">
                <svg
                  className="w-6 h-6 text-zinc-950 dark:text-[#38BDF8]"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.75"
                >
                  <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
                  <path d="M12 7v8" />
                  <path d="M8.5 10.5h7" />
                  <path d="M9 15h6" />
                </svg>
              </div>
              <h2 className="text-lg font-semibold text-zinc-950 dark:text-slate-100 tracking-tight">
                NyayaCore Legal Intelligence
              </h2>
              <p className="text-xs text-zinc-500 dark:text-slate-400 mt-1 max-w-md">
                Query BNS, BNSS, and BSA statutes, retrieve tiered SOP checklists, or draft court-ready notices offline.
              </p>

              {/* 2x2 Starter Scenario Cards */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full mt-7 text-left">
                {STARTER_SCENARIOS.map((s) => (
                  <button
                    key={s.title}
                    type="button"
                    onClick={() => sendQuery(s.query)}
                    className="group border border-zinc-200 rounded-xl p-4 bg-white hover:border-zinc-400 hover:bg-zinc-50 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-200 dark:hover:border-[#38BDF8]/50 dark:hover:bg-[#151D2E] transition-all duration-150"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-zinc-950 dark:text-slate-100">{s.title}</span>
                      <span className="text-zinc-400 group-hover:text-zinc-950 dark:text-slate-500 dark:group-hover:text-[#38BDF8] text-xs transition-colors">
                        →
                      </span>
                    </div>
                    <p className="text-[11px] font-mono text-zinc-500 dark:text-slate-400 mt-1">{s.subtitle}</p>
                    <p className="text-xs text-zinc-600 dark:text-slate-300 mt-2 line-clamp-2 leading-relaxed">
                      {s.query}
                    </p>
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, i) => {
            if (msg.role === "user") {
              return (
                <div key={i} className="flex justify-end">
                  <div className="max-w-xl rounded-xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap bg-zinc-950 text-white shadow-2xs dark:bg-[#172033] dark:border dark:border-[#38BDF8]/30 dark:text-slate-100">
                    {msg.content}
                  </div>
                </div>
              );
            }

            const isAbstained =
              Boolean(msg.abstained) ||
              msg.content.toLowerCase().includes("insufficient information");
            const pillLabel = formatIntentPill(msg);
            const intentDarkClass = isAbstained
              ? "dark:bg-rose-950/60 dark:border-rose-500/30 dark:text-rose-300"
              : pillLabel === "LEGAL DRAFT"
              ? "dark:bg-emerald-950/60 dark:border-emerald-500/30 dark:text-emerald-300"
              : "dark:bg-sky-950/60 dark:border-sky-500/30 dark:text-sky-300";

            return (
              <div key={i} className="flex justify-start">
                <div className="w-full rounded-xl border border-zinc-200 bg-white dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-200 shadow-2xs overflow-hidden">
                  {/* Top Metadata Strip */}
                  <div className="flex items-center justify-between gap-2 px-4 py-2 border-b border-zinc-200 bg-zinc-50/80 dark:bg-[#0D121B] dark:border-[#1E293B]">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span
                        className={`font-mono text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded border ${
                          isAbstained
                            ? "bg-amber-50 text-amber-800 border-amber-200"
                            : "bg-zinc-950 text-white border-zinc-950"
                        } ${intentDarkClass}`}
                      >
                        {pillLabel}
                      </span>
                      {msg.is_hinglish && (
                        <span className="font-mono text-[10px] uppercase tracking-wider px-2 py-0.5 rounded border border-zinc-300 bg-white text-zinc-700 dark:bg-amber-950/50 dark:border-amber-500/30 dark:text-amber-300">
                          HINGLISH → LEGAL ENGLISH
                        </span>
                      )}
                    </div>

                    {!msg.streaming && (
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          onClick={async () => {
                            await navigator.clipboard.writeText(msg.content).catch(() => {});
                            setCopiedMsgIdx(i);
                            setTimeout(() => setCopiedMsgIdx((cur) => (cur === i ? null : cur)), 1800);
                          }}
                          className="text-[11px] font-medium text-zinc-600 hover:text-zinc-950 border border-zinc-200 bg-white hover:bg-zinc-100 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-300 dark:hover:border-[#38BDF8]/50 dark:hover:text-[#38BDF8] px-2 py-0.5 rounded transition-colors"
                        >
                          {copiedMsgIdx === i ? "Copied ✓" : "Copy"}
                        </button>
                        {canExportRedacted && (
                          <button
                            type="button"
                            onClick={handleExportRedacted}
                            disabled={exportingRedacted}
                            className="text-[11px] font-medium text-zinc-600 hover:text-zinc-950 border border-zinc-200 bg-white hover:bg-zinc-100 dark:bg-[#111622] dark:border-[#1E293B] dark:text-slate-300 dark:hover:border-[#38BDF8]/50 dark:hover:text-[#38BDF8] px-2 py-0.5 rounded transition-colors disabled:opacity-50"
                          >
                            {exportingRedacted ? "Redacting…" : "Export Redacted (.MD)"}
                          </button>
                        )}
                      </div>
                    )}
                  </div>

                  {/* Response Body */}
                  <div className="p-4">
                    {isAbstained ? (
                      <div className="bg-zinc-50 border border-zinc-200 border-l-2 border-l-zinc-400 dark:bg-[#0D121B] dark:border-[#1E293B] dark:border-l-rose-500/60 dark:text-slate-300 rounded-md p-3.5 text-sm text-zinc-700 leading-relaxed whitespace-pre-wrap">
                        {renderContent(msg.content, onCitationClick)}
                      </div>
                    ) : (
                      <div
                        className={`text-sm text-zinc-900 dark:text-slate-200 leading-relaxed space-y-2 whitespace-pre-wrap ${
                          msg.streaming ? "stream-cursor" : ""
                        }`}
                      >
                        {renderContent(msg.content, onCitationClick)}
                      </div>
                    )}

                    {/* Dedicated Source Citations Footer */}
                    {msg.citations && msg.citations.length > 0 && !isAbstained && (
                      <div className="mt-4 pt-3 border-t border-zinc-200 dark:border-[#1E293B]">
                        <div className="text-[10px] font-mono font-semibold text-zinc-400 dark:text-slate-500 uppercase tracking-wider mb-2">
                          Verified Sources
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {msg.citations.map((tag, j) => {
                            const parsed = parseCitationBadge(tag);
                            return (
                              <button
                                key={j}
                                type="button"
                                onClick={() => parsed && onCitationClick(parsed)}
                                className="inline-flex items-center gap-1.5 text-[11px] font-mono text-zinc-800 bg-zinc-50 hover:bg-zinc-100 border border-zinc-200 hover:border-zinc-400 dark:bg-[#0D121B] dark:border-[#38BDF8]/40 dark:text-[#38BDF8] dark:hover:bg-[#38BDF8]/15 px-2.5 py-1 rounded-md transition-colors tabular-nums"
                              >
                                <svg
                                  className="w-3 h-3 text-zinc-500 dark:text-[#38BDF8] shrink-0"
                                  viewBox="0 0 24 24"
                                  fill="none"
                                  stroke="currentColor"
                                  strokeWidth="1.75"
                                >
                                  <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                                  <polyline points="14 2 14 8 20 8" />
                                </svg>
                                <span>
                                  {parsed ? `${parsed.doc_id} · p.${parsed.page_num}` : tag}
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
          <div ref={bottomRef} />
        </div>
      </div>

      {/* Ergonomic Bottom Composer Dock */}
      <div className="border-t border-zinc-200 bg-white dark:bg-[#0A0E14] dark:border-[#1E293B] px-4 sm:px-6 py-3 shrink-0">
        <div className="max-w-3xl mx-auto rounded-xl bg-white border border-zinc-300 shadow-sm focus-within:border-zinc-900 dark:bg-[#111622] dark:border-[#1E293B] dark:focus-within:border-[#38BDF8]/60 transition-all duration-150">
          {/* Top Metadata Strip inside Composer */}
          <div className="flex items-center justify-between gap-3 px-3.5 py-2 border-b border-zinc-200 bg-zinc-50/70 dark:bg-[#0D121B] dark:border-[#1E293B] rounded-t-xl">
            <div className="flex items-center gap-2">
              <label className="text-[11px] font-mono font-medium text-zinc-500 dark:text-slate-400 whitespace-nowrap">
                Case / FIR Ref:
              </label>
              <input
                type="text"
                value={caseRef}
                onChange={(e) => setCaseRef(e.target.value)}
                placeholder="e.g. FIR-2026-105"
                className="w-44 text-xs font-mono border border-zinc-200 rounded-md px-2.5 py-1 bg-white text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-[#38BDF8]"
              />
            </div>
            <span className="hidden sm:inline text-[11px] text-zinc-500 dark:text-slate-400">
              Supports English, Hindi &amp; Hinglish
            </span>
          </div>

          {/* Auto-expanding Textarea */}
          <div className="px-3.5 pt-2.5">
            <textarea
              ref={textareaRef}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  sendQuery();
                }
              }}
              placeholder="Describe the incident, ask a statutory crosswalk, or request a BNSS notice draft…"
              rows={2}
              disabled={streaming || transcribing}
              className="w-full text-sm text-zinc-950 placeholder:text-zinc-400 bg-transparent dark:bg-[#0D121B] dark:text-slate-100 dark:placeholder:text-slate-500 dark:rounded-md dark:px-2.5 dark:py-1.5 resize-none focus:outline-none disabled:opacity-60"
            />
          </div>

          {/* Bottom Toolbar */}
          <div className="flex items-center justify-between gap-2 px-3.5 pb-2.5 pt-1">
            <button
              type="button"
              onClick={toggleVoiceDictation}
              disabled={streaming || transcribing}
              className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1.5 rounded-md border transition-all duration-150 disabled:opacity-50 ${
                recording
                  ? "bg-zinc-950 text-white border-zinc-950 dark:bg-[#0EA5E9] dark:text-slate-950 dark:border-[#0EA5E9]"
                  : "bg-white text-zinc-700 border-zinc-200 hover:border-zinc-400 hover:bg-zinc-50 dark:bg-[#0D121B] dark:border-[#1E293B] dark:text-slate-300 dark:hover:border-[#38BDF8]/50 dark:hover:text-[#38BDF8]"
              }`}
            >
              <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
                <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                <line x1="12" y1="19" x2="12" y2="23" />
                <line x1="8" y1="23" x2="16" y2="23" />
              </svg>
              {recording && (
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
              )}
              <span className="tabular-nums">
                {transcribing
                  ? "Transcribing…"
                  : recording
                  ? `Stop (${recordingSec}s)`
                  : "Dictate (Offline)"}
              </span>
            </button>

            <div className="flex items-center gap-3">
              <span className="hidden md:inline text-[11px] text-zinc-400 dark:text-slate-500">
                Enter to send · Shift+Enter for new line
              </span>
              <button
                type="button"
                onClick={() => sendQuery()}
                disabled={streaming || !query.trim()}
                className="bg-zinc-950 hover:bg-zinc-800 text-white text-xs font-semibold px-4 py-1.5 rounded-md dark:bg-[#0EA5E9] dark:text-slate-950 dark:font-semibold dark:hover:bg-[#38BDF8] transition-all duration-150 disabled:opacity-40"
              >
                {streaming ? "Generating…" : "Send"}
              </button>
            </div>
          </div>
        </div>
      </div>
    </main>
  );
}
