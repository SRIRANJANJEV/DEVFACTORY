import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { useApi } from "../lib/hooks";

const NAV: [string, string, string][] = [
  ["/", "Overview", "M3 12l9-9 9 9M5 10v10h14V10"],
  ["/new", "New Factory Run", "M12 5v14M5 12h14"],
  ["/repositories", "Repositories", "M4 6h16M4 12h16M4 18h10"],
  ["/intelligence", "Repository Intelligence", "M12 3a9 9 0 100 18 9 9 0 000-18zm0 5v4l3 2"],
  ["/discovery", "Task Discovery", "M11 4a7 7 0 100 14 7 7 0 000-14zm9 16l-4-4"],
  ["/factory", "Task Factory", "M3 21V9l6 4V9l6 4V5l6 4v12z"],
  ["/taskproof", "TaskProof", "M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7z"],
  ["/harbor", "Harbor Validation", "M12 3v18M5 10l7-7 7 7M4 21h16"],
  ["/evidence", "Evidence Centre", "M6 3h9l5 5v13H6zM14 3v6h6"],
  ["/history", "Run History", "M12 8v5l3 2M3 12a9 9 0 109-9 9 9 0 00-7 3.3M3 4v4h4"],
  ["/settings", "Settings", "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12l2-1-2-4-2 .5-1.5-1L15 4h-6l-.5 2.5-1.5 1L5 7l-2 4 2 1v0l-2 1 2 4 2-.5 1.5 1L9 20h6l.5-2.5 1.5-1 2 .5 2-4z"],
];

export default function Layout({ children }: { children: ReactNode }) {
  const health = useApi<{ status: string }>("/api/system/health", 15000);
  const settings = useApi<{ llm_mode: string; llm_model: string }>("/api/system/settings");
  return (
    <div className="flex h-full">
      <aside className="scroll-thin flex w-64 shrink-0 flex-col overflow-y-auto border-r border-ink-800 bg-ink-900/60">
        <div className="px-5 pt-6 pb-5">
          <div className="flex items-center gap-2.5">
            <div className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-brand-400 to-brand-500 text-sm font-bold text-white shadow-lg shadow-brand-500/30">DF</div>
            <div>
              <div className="text-sm font-semibold tracking-wide text-white">DEVFACTORY</div>
              <div className="text-[10px] uppercase tracking-[0.15em] text-ink-400">Team VISION X</div>
            </div>
          </div>
          <div className="mt-3 text-[11px] leading-snug text-ink-400">Generate. Challenge. Validate. Prove.</div>
        </div>
        <nav className="flex-1 space-y-0.5 px-3">
          {NAV.map(([to, label, d]) => (
            <NavLink key={to} to={to} end={to === "/"}
              className={({ isActive }) => `flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] transition ${isActive ? "bg-brand-500/15 text-white ring-1 ring-brand-500/30" : "text-ink-300 hover:bg-ink-800 hover:text-white"}`}>
              <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-ink-800 px-5 py-4 text-[11px] text-ink-400">
          <div className="flex items-center gap-2">
            <span className={`h-2 w-2 rounded-full ${health.data?.status === "ok" ? "bg-ok-400" : "bg-bad-400"}`} />
            API {health.data?.status === "ok" ? "connected" : health.error ? "unreachable" : "…"}
          </div>
          {settings.data && <div className="mt-1.5">LLM {settings.data.llm_mode.replace("LLMMode.", "")} · {settings.data.llm_model}</div>}
        </div>
      </aside>
      <main className="scroll-thin flex-1 overflow-y-auto bg-[radial-gradient(ellipse_at_top,rgba(91,124,250,0.07),transparent_55%)]">{children}</main>
    </div>
  );
}
