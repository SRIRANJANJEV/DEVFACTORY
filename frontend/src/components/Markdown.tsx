import type { ReactNode } from "react";

// Minimal, safe markdown renderer for our own generated reports (headings, lists, tables, code, bold).
function inline(text: string): ReactNode[] {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g);
  return parts.map((p, i) => {
    if (p.startsWith("`") && p.endsWith("`")) return <code key={i} className="rounded bg-ink-800 px-1 py-0.5 font-mono text-[0.85em]">{p.slice(1, -1)}</code>;
    if (p.startsWith("**")) return <strong key={i} className="text-white">{p.slice(2, -2)}</strong>;
    if (p.startsWith("*") && p.length > 2) return <em key={i}>{p.slice(1, -1)}</em>;
    return p;
  });
}

export function Markdown({ text }: { text: string }) {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const out: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (l.startsWith("```")) {
      const buf: string[] = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) buf.push(lines[i++]);
      i++;
      out.push(<pre key={i} className="scroll-thin my-3 overflow-auto rounded-lg bg-ink-950 p-3 font-mono text-xs ring-1 ring-ink-700">{buf.join("\n")}</pre>);
      continue;
    }
    if (l.startsWith("|")) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].startsWith("|")) {
        const cells = lines[i].split("|").slice(1, -1).map((c) => c.trim());
        if (!cells.every((c) => /^:?-+:?$/.test(c))) rows.push(cells);
        i++;
      }
      out.push(
        <div key={i} className="scroll-thin my-3 overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr>{rows[0]?.map((c, j) => <th key={j} className="border-b border-ink-700 px-3 py-2 text-left text-xs uppercase tracking-wider text-ink-400">{inline(c)}</th>)}</tr></thead>
            <tbody>{rows.slice(1).map((r, k) => <tr key={k} className="border-b border-ink-800">{r.map((c, j) => <td key={j} className="px-3 py-2 align-top">{inline(c)}</td>)}</tr>)}</tbody>
          </table>
        </div>,
      );
      continue;
    }
    const h = /^(#{1,4})\s+(.*)$/.exec(l);
    if (h) {
      const sz = ["text-xl", "text-lg", "text-base", "text-sm"][h[1].length - 1];
      out.push(<div key={i} className={`${sz} mt-5 mb-2 font-semibold text-white`}>{inline(h[2])}</div>);
    } else if (/^\s*[-*]\s+/.test(l)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*[-*]\s+/, ""));
      out.push(<ul key={i} className="my-2 list-disc space-y-1 pl-6">{items.map((t, k) => <li key={k}>{inline(t)}</li>)}</ul>);
      continue;
    } else if (l.trim()) {
      out.push(<p key={i} className="my-2 leading-relaxed">{inline(l)}</p>);
    }
    i++;
  }
  return <div className="text-sm text-ink-100">{out}</div>;
}
