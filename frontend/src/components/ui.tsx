import type { ReactNode } from "react";

export function Page({ title, subtitle, actions, children }: { title: string; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto max-w-[1400px] px-8 py-8">
      <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">{title}</h1>
          {subtitle && <p className="mt-1.5 max-w-3xl text-sm text-ink-300">{subtitle}</p>}
        </div>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </header>
      <div className="space-y-6">{children}</div>
    </div>
  );
}

export function Card({ title, right, children, className = "", pad = true }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={`rounded-xl border border-ink-700/70 bg-ink-900/80 shadow-[0_1px_0_0_rgba(255,255,255,0.03)_inset] ${className}`}>
      {(title || right) && (
        <div className="flex items-center justify-between gap-3 border-b border-ink-700/60 px-5 py-3">
          <h2 className="text-[13px] font-semibold uppercase tracking-wider text-ink-300">{title}</h2>
          {right}
        </div>
      )}
      <div className={pad ? "p-5" : ""}>{children}</div>
    </section>
  );
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "ok" | "warn" | "bad" }) {
  const c = tone === "ok" ? "text-ok-400" : tone === "warn" ? "text-warn-400" : tone === "bad" ? "text-bad-400" : "text-white";
  return (
    <div className="rounded-xl border border-ink-700/70 bg-gradient-to-b from-ink-850 to-ink-900 p-5">
      <div className="text-xs font-medium uppercase tracking-wider text-ink-400">{label}</div>
      <div className={`mt-2 text-3xl font-semibold tabular-nums ${c}`}>{value}</div>
      {hint && <div className="mt-1 text-xs text-ink-400">{hint}</div>}
    </div>
  );
}

const TONES: Record<string, string> = {
  ok: "bg-ok-400/10 text-ok-400 ring-ok-400/25",
  warn: "bg-warn-400/10 text-warn-400 ring-warn-400/25",
  bad: "bg-bad-400/10 text-bad-400 ring-bad-400/25",
  info: "bg-brand-500/10 text-brand-400 ring-brand-400/25",
  muted: "bg-ink-700/50 text-ink-300 ring-ink-600",
};
export function toneFor(status: string | null | undefined): keyof typeof TONES {
  const s = (status || "").toLowerCase();
  if (["completed", "certified", "pass", "passed", "ok", "killed", "verified", "true"].includes(s)) return "ok";
  if (["running", "started", "in_progress", "pending", "paused", "info", "generating", "verifying"].includes(s)) return "info";
  if (["warn", "warning", "not_executed", "requires_human_signoff", "interrupted", "survived", "experimental", "skipped"].includes(s)) return "warn";
  if (["failed", "fail", "rejected", "error", "cancelled", "docker_failure", "environment_failure", "false", "invalid"].includes(s)) return "bad";
  return "muted";
}
export function Badge({ children, tone }: { children: ReactNode; tone?: keyof typeof TONES }) {
  const t = tone ?? toneFor(String(children));
  return <span className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${TONES[t]}`}>{children}</span>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-ink-700 px-6 py-12 text-center">
      <div className="text-sm font-medium text-ink-100">{title}</div>
      {children && <div className="mx-auto mt-2 max-w-xl text-sm text-ink-400">{children}</div>}
    </div>
  );
}

export function ErrorBox({ error }: { error: string | null | undefined }) {
  if (!error) return null;
  return <div className="rounded-lg border border-bad-400/30 bg-bad-400/5 px-4 py-3 text-sm text-bad-400">{error}</div>;
}

export function Loading({ what = "Loading" }: { what?: string }) {
  return <div className="animate-pulse py-8 text-center text-sm text-ink-400">{what}…</div>;
}

export function Button({ children, onClick, kind = "secondary", disabled, type = "button" }: { children: ReactNode; onClick?: () => void; kind?: "primary" | "secondary" | "danger"; disabled?: boolean; type?: "button" | "submit" }) {
  const k = kind === "primary" ? "bg-brand-500 text-white hover:bg-brand-400" : kind === "danger" ? "bg-bad-400/10 text-bad-400 ring-1 ring-bad-400/30 hover:bg-bad-400/20" : "bg-ink-800 text-ink-100 ring-1 ring-ink-600 hover:bg-ink-700";
  return (
    <button type={type} disabled={disabled} onClick={onClick} className={`rounded-lg px-3.5 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${k}`}>
      {children}
    </button>
  );
}

export function Table({ head, children, empty }: { head: ReactNode[]; children: ReactNode; empty?: boolean }) {
  return (
    <div className="scroll-thin overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-ink-700 text-xs uppercase tracking-wider text-ink-400">
            {head.map((h, i) => <th key={i} className="whitespace-nowrap px-4 py-2.5 font-medium">{h}</th>)}
          </tr>
        </thead>
        <tbody className="divide-y divide-ink-800">{children}</tbody>
      </table>
      {empty && <div className="py-8 text-center text-sm text-ink-400">Nothing recorded yet.</div>}
    </div>
  );
}
export const Td = ({ children, mono, className = "" }: { children: ReactNode; mono?: boolean; className?: string }) => (
  <td className={`px-4 py-2.5 align-top ${mono ? "font-mono text-xs" : ""} ${className}`}>{children}</td>
);

export function Code({ children, max = "28rem" }: { children: string; max?: string }) {
  return (
    <pre className="scroll-thin overflow-auto rounded-lg border border-ink-700 bg-ink-950 p-4 font-mono text-xs leading-relaxed text-ink-100" style={{ maxHeight: max }}>
      {children}
    </pre>
  );
}

export function KV({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-2 text-sm">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-ink-400">{k}</dt>
          <dd className="min-w-0 break-words text-ink-100">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="text-xs font-medium uppercase tracking-wider text-ink-400">{label}</span>
      <div className="mt-1.5">{children}</div>
      {hint && <span className="mt-1 block text-xs text-ink-400">{hint}</span>}
    </label>
  );
}
export const inputCls = "w-full rounded-lg border border-ink-600 bg-ink-950 px-3 py-2 text-sm text-ink-100 outline-none transition focus:border-brand-400 focus:ring-2 focus:ring-brand-500/20";

export function Tabs<T extends string>({ value, onChange, tabs }: { value: T; onChange: (v: T) => void; tabs: [T, string][] }) {
  return (
    <div className="flex gap-1 rounded-lg bg-ink-900 p-1 ring-1 ring-ink-700">
      {tabs.map(([v, l]) => (
        <button key={v} onClick={() => onChange(v)} className={`rounded-md px-3 py-1.5 text-sm transition ${value === v ? "bg-ink-700 text-white" : "text-ink-300 hover:text-white"}`}>{l}</button>
      ))}
    </div>
  );
}
