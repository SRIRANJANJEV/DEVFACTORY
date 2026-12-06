import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Badge, Card, Empty, ErrorBox, inputCls, KV, Loading, Page, Stat, Table, Td } from "../components/ui";
import { enc } from "../lib/api";
import { useApi } from "../lib/hooks";

type Intel = {
  repo_id: string; base_commit: string; architecture_summary: string; build_system: string; files: number;
  source_files: string[]; test_files: string[]; test_inventory: Record<string, number>; entry_points: string[];
  dependency_graph: Record<string, string[]>; source_to_tests: Record<string, string[]>;
  symbols: { name: string; file: string; kind: string; line: number; public: boolean; doc: string | null }[];
  seams: { id: string; description: string; evidence: string; [k: string]: unknown }[];
  constraints: string[]; analysis_limits: string[]; config_files: string[];
};

export default function Intelligence() {
  const [p] = useSearchParams();
  const repo = p.get("repo") || "pallets/click";
  const { data, error, loading } = useApi<{ intel: Intel; snapshot: Record<string, unknown> | null }>(`/api/repositories/${enc(repo).replace(/%2F/g, "/")}/intelligence`);
  const [q, setQ] = useState("");
  const intel = data?.intel;
  const syms = useMemo(() => (intel?.symbols ?? []).filter((s) => s.public && (!q || `${s.file} ${s.name}`.toLowerCase().includes(q.toLowerCase()))).slice(0, 200), [intel, q]);
  const tests = intel ? Object.values(intel.test_inventory).reduce((a, b) => a + b, 0) : 0;
  return (
    <Page title="Repository Intelligence" subtitle={`Static analysis of ${repo} at the pinned base commit. Seams are where new behaviour can be added; the limits section states what this analysis cannot see.`}>
      {loading ? <Loading /> : error ? <><ErrorBox error={error} /><Empty title="No analysis yet">Run the pipeline (or acquire the repository and start a run) to produce repository intelligence.</Empty></> : intel && (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
            <Stat label="Source modules" value={intel.source_files.length} />
            <Stat label="Test files" value={intel.test_files.length} />
            <Stat label="Test functions" value={tests} hint="static count" />
            <Stat label="Symbols" value={intel.symbols.length} hint={`${intel.symbols.filter((s) => s.public).length} public`} />
            <Stat label="Seams" value={intel.seams.length} />
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <Card title="Summary">
              <p className="text-sm leading-relaxed text-ink-100">{intel.architecture_summary}</p>
              <div className="mt-4"><KV rows={[["Base commit", <span className="font-mono text-xs">{intel.base_commit}</span>], ["Build system", intel.build_system], ["Entry points", intel.entry_points.join(", ")], ["Release", String(data?.snapshot?.release_tag ?? "—")], ["Licence", String(data?.snapshot?.license ?? "—")]]} /></div>
            </Card>
            <Card title="Constraints and analysis limits">
              <ul className="space-y-2 text-sm">
                {intel.constraints.map((c) => <li key={c} className="flex gap-2"><Badge tone="info">constraint</Badge>{c}</li>)}
                {intel.analysis_limits.map((c) => <li key={c} className="flex gap-2"><Badge tone="warn">limit</Badge>{c}</li>)}
              </ul>
            </Card>
          </div>
          <Card title="Extension seams" pad={false}>
            <Table head={["Seam", "Description", "Evidence"]}>
              {intel.seams.map((s) => <tr key={s.id}><Td mono>{s.id}</Td><Td>{s.description}</Td><Td className="text-ink-400">{s.evidence}</Td></tr>)}
            </Table>
          </Card>
          <div className="grid gap-6 lg:grid-cols-2">
            <Card title="Module dependency graph" pad={false}>
              <Table head={["Module", "Imports"]}>
                {Object.entries(intel.dependency_graph).map(([m, deps]) => <tr key={m}><Td mono>{m}</Td><Td className="text-xs text-ink-300">{deps.join(", ") || "—"}</Td></tr>)}
              </Table>
            </Card>
            <Card title="Source → tests (name references)" pad={false}>
              <Table head={["Source", "Tests"]}>
                {Object.entries(intel.source_to_tests).map(([s, t]) => <tr key={s}><Td mono>{s}</Td><Td className="text-xs text-ink-300">{t.length} files: {t.slice(0, 4).join(", ")}{t.length > 4 ? "…" : ""}</Td></tr>)}
              </Table>
            </Card>
          </div>
          <Card title="Public symbols" right={<input className={`${inputCls} w-64`} placeholder="filter" value={q} onChange={(e) => setQ(e.target.value)} />} pad={false}>
            <Table head={["Symbol", "Kind", "File", "Line"]}>
              {syms.map((s) => <tr key={`${s.file}:${s.name}:${s.line}`}><Td mono>{s.name}</Td><Td>{s.kind}</Td><Td mono className="text-ink-400">{s.file}</Td><Td>{s.line}</Td></tr>)}
            </Table>
          </Card>
        </>
      )}
    </Page>
  );
}
