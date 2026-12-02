import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NyayaCore – Legal Intelligence Platform",
  description: "Air-gapped CPU-only Statutory & Procedural Legal RAG for Law Enforcement",
};

const THEME_INIT_SCRIPT = `
(function() {
  try {
    var saved = localStorage.getItem("nyayacore-theme");
    var isDark = saved === "dark" || (!saved && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
    if (isDark) {
      document.documentElement.classList.add("dark");
    } else {
      document.documentElement.classList.remove("dark");
    }
  } catch (e) {}
})();
`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="bg-white text-zinc-950 dark:bg-[#0A0E14] dark:text-slate-100 antialiased selection:bg-zinc-900 selection:text-white dark:selection:bg-[#0EA5E9] dark:selection:text-slate-950">
        {children}
      </body>
    </html>
  );
}
