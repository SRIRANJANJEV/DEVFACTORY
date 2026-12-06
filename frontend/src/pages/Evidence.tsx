import { useMemo, useState } from "react";
import { Markdown } from "../components/Markdown";
import { Badge, Card, Code, Empty, ErrorBox, inputCls, Loading, Page, Table, Tabs, Td } from "../components/ui";
import { when } from "../lib/format";
import { useApi } from "../lib/hooks";
import type { ComplianceRow } from "../lib/types";

export default function Evidence() {
  const tree = useApi<{ path: string; size: number }[]>("/api/evidence", 10000);
  const comp = useApi<{ run_id: string; generated_at: string; rules: ComplianceRow[] }>("/api/compliance", 10000);
  const [tab, setTab] = useState<"compliance" | "summary" | "files">("compliance");
  const [file, setFile] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const content = useApi<{ content: string }>(file ? `/api/evidence/file?path=${encodeURIComponent(file)}` : null);
  const summary = useApi<{ content: string }>(tab === "summary" ? `/api/evidence/file?path=RUN_SUMMARY.md` : null);
  const files = useMemo(() => (tree.data ?? []).filter((f) => !q || f.path.toLowerCase().includes(q.toLowerCase())), [tree.data, q]);
  const counts = (comp.data?.rules ?? []).reduce<Record<string, number>>((a, r) => ({ ...a, [r.status]: (a[r.status] ?? 0) + 1 }), {});

  return (
    <Page title="Evidence Centre" subtitle="Everything a reviewer needs: R1–R19 compliance with evidence pointers, the run summary, certificates, mutation reports, probe results, Harbor logs and provenance. Rules that need a human say so instead of passing."
      actions={<Tabs value={tab} onChange={setTab} tabs={[["compliance", "Compliance"], ["summary", "Run summary"], ["files", "Files"]]} />}>
      {tab === "compliance" && (comp.error ? <Empty title="No compliance report yet">It is written at the end of every run.</Empty> : !comp.data ? <Loading /> : (
        <Card title={<span className="normal-case tracking-normal">Run <span className="font-mono">{comp.data.run_id}</span> · {when(comp.data.generated_at)}</span>}
          right={<div className="flex gap-2">{Object.entries(counts).map(([s, n]) => <Badge key={s}>{`${s}: ${n}`}</Badge>)}</div>} pad={false}>
          <Table head={["Rule", "Requirement", "Status", "Evidence", "Reason"]}>
            {comp.data.rules.map((r) => (
              <tr key={r.rule_id}><Td mono>{r.rule_id}</Td><Td>{r.description}</Td><Td><Badge>{r.status}</Badge></Td><Td className="max-w-xs text-xs text-ink-400">{r.evidence}</Td><Td className="max-w-sm text-xs text-ink-300">{r.failure_reason || "—"}</Td></tr>
            ))}
          </Table>
        </Card>
      ))}
      {tab === "summary" && <Card>{summary.error ? <ErrorBox error={summary.error} /> : summary.data ? <Markdown text={summary.data.content} /> : <Loading />}</Card>}
      {tab === "files" && (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card title="Evidence files" right={<input className={`${inputCls} w-40`} placeholder="filter" value={q} onChange={(e) => setQ(e.target.value)} />}>
            {!files.length ? <div className="text-sm text-ink-400">No evidence yet.</div> : (
              <ul className="scroll-thin max-h-[40rem] space-y-1 overflow-y-auto font-mono text-xs">
                {files.map((f) => (
                  <li key={f.path} className="flex justify-between gap-2">
                    <button className={`truncate text-left hover:text-brand-400 ${file === f.path ? "text-brand-400" : "text-ink-300"}`} onClick={() => setFile(f.path)}>{f.path}</button>
                    <span className="shrink-0 text-ink-600">{(f.size / 1024).toFixed(1)}k</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <div className="lg:col-span-2">
            {file ? (
              <Card title={file} right={<a className="text-xs text-brand-400 hover:underline" href={`/api/evidence/file?path=${encodeURIComponent(file)}&download=true`}>download</a>}>
                {content.error ? <ErrorBox error={content.error} /> : !content.data ? <Loading /> : file.endsWith(".md") ? <Markdown text={content.data.content} /> : <Code max="44rem">{file.endsWith(".json") ? (() => { try { return JSON.stringify(JSON.parse(content.data.content), null, 2); } catch { return content.data.content; } })() : content.data.content}</Code>}
              </Card>
            ) : <Empty title="Select a file" />}
          </div>
        </div>
      )}
    </Page>
  );
}
