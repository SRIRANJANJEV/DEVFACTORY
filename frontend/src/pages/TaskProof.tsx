import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Markdown } from "../components/Markdown";
import { Badge, Card, Code, Empty, ErrorBox, inputCls, KV, Loading, Page, Stat, Table, Tabs, Td } from "../components/ui";
import { num, short, when } from "../lib/format";
import { useApi } from "../lib/hooks";
import type { Certificate, Task } from "../lib/types";

type TaskDetail = { task: Task | null; files: string[]; instruction: string | null; task_toml: string | null };

export default function TaskProof() {
  const [p, setP] = useSearchParams();
  const tasks = useApi<Task[]>("/api/tasks", 10000);
  const taskId = p.get("task") || tasks.data?.[0]?.id || null;
  const cert = useApi<Certificate>(taskId ? `/api/tasks/${taskId}/certificate` : null);
  const detail = useApi<TaskDetail>(taskId ? `/api/tasks/${taskId}` : null);
  const [tab, setTab] = useState<"gates" | "mutation" | "probes" | "trace" | "package">("gates");
  const [mfilter, setMfilter] = useState("all");
  const [file, setFile] = useState<string | null>(null);
  const fileData = useApi<{ content: string }>(taskId && file ? `/api/tasks/${taskId}/file?path=${encodeURIComponent(file)}` : null);
  const c = cert.data;
  const mutants = useMemo(() => (c?.mutants ?? []).filter((m) => mfilter === "all" || m.status === mfilter), [c, mfilter]);

  return (
    <Page title="TaskProof" subtitle="Each certificate records what was actually executed: criterion traceability, upstream novelty, flakiness, diff-scoped mutation testing, and adversarial probes (nop, oracle, stubbed and hard-coded cheats, partial implementation, clause-violating variants)."
      actions={<select className={`${inputCls} w-72`} value={taskId ?? ""} onChange={(e) => { setP({ task: e.target.value }); setFile(null); }}>
        {!tasks.data?.length && <option value="">no tasks yet</option>}
        {tasks.data?.map((t) => <option key={t.id} value={t.id}>{t.id} · {t.status}</option>)}
      </select>}>
      {!taskId ? <Empty title="No certified tasks yet">Tasks appear here once a run certifies them.</Empty> : cert.error ? <ErrorBox error={cert.error} /> : !c ? <Loading /> : (
        <>
          <Card>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="text-lg font-semibold text-white">{detail.data?.task?.title ?? c.task_id}</div>
                <div className="mt-1 text-sm text-ink-300">{c.headline}</div>
                <div className="mt-2 text-xs text-ink-400">base {short(c.base_commit, 12)} · certified {when(c.created_at)} · origin {detail.data?.task?.origin ?? "—"}</div>
              </div>
              <Badge tone={c.overall === "certified" ? "ok" : "bad"}>{c.overall}</Badge>
            </div>
            {c.rejection_reasons.length > 0 && <div className="mt-3"><ErrorBox error={c.rejection_reasons.join("; ")} /></div>}
          </Card>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
            <Stat label="Mutation score" value={num(c.mutation.score, 4)} hint={`${c.mutation.killed}/${c.mutation.total} killed · threshold ${c.mutation.threshold}`} tone={c.mutation.score >= c.mutation.threshold ? "ok" : "bad"} />
            <Stat label="Criteria covered" value={`${c.criteria_covered}/${c.criteria_total}`} tone={c.criteria_covered === c.criteria_total ? "ok" : "bad"} />
            <Stat label="Gates passed" value={`${c.gates.filter((g) => g.passed).length}/${c.gates.length}`} tone={c.gates.every((g) => g.passed || !g.mandatory) ? "ok" : "bad"} />
            <Stat label="Probes" value={`${c.probes.filter((x) => x.passed).length}/${c.probes.length}`} />
            <Stat label="Survived mutants" value={c.mutation.survived} hint="may include equivalent mutants" tone={c.mutation.survived ? "warn" : "ok"} />
          </div>
          <Tabs value={tab} onChange={setTab} tabs={[["gates", "Gates"], ["mutation", "Mutation testing"], ["probes", "Probes"], ["trace", "Traceability"], ["package", "Task package"]]} />
          {tab === "gates" && (
            <Card pad={false}>
              <Table head={["Gate", "Mandatory", "Result", "Detail"]}>
                {c.gates.map((g) => <tr key={g.gate}><Td mono>{g.gate}</Td><Td>{g.mandatory ? "yes" : "no"}</Td><Td><Badge tone={g.passed ? "ok" : "bad"}>{g.passed ? "pass" : "fail"}</Badge></Td><Td className="text-ink-300">{g.detail}</Td></tr>)}
              </Table>
            </Card>
          )}
          {tab === "mutation" && (
            <Card title={c.mutation.tool} right={<Tabs value={mfilter} onChange={setMfilter} tabs={[["all", "All"], ["killed", "Killed"], ["survived", "Survived"], ["invalid", "Invalid"]]} />} pad={false}>
              <div className="px-5 py-3 text-xs text-ink-400">{c.mutation.sites_found ?? "?"} sites found on changed lines; {c.mutation.sampled ?? c.mutation.total} sampled. {c.mutation.note}</div>
              <Table head={["Id", "Location", "Operator", "Status", "Reward", "First failing test"]} empty={!mutants.length}>
                {mutants.map((m) => (
                  <tr key={m.id}><Td mono>{m.id}</Td><Td mono className="text-ink-400">{m.file}:{m.line}</Td><Td>{m.description}</Td><Td><Badge>{m.status}</Badge></Td><Td>{num(m.reward, 4)}</Td><Td mono className="text-ink-400">{m.failing_tests?.[0]?.split("::").pop() ?? "—"}</Td></tr>
                ))}
              </Table>
            </Card>
          )}
          {tab === "probes" && (
            <Card pad={false}>
              <Table head={["Probe", "Kind", "Reward", "Expected", "Result", "Detail"]}>
                {c.probes.map((x) => <tr key={x.name}><Td mono>{x.name}</Td><Td><Badge tone="muted">{x.kind}</Badge></Td><Td>{num(x.reward, 6)}</Td><Td mono>{x.expected}</Td><Td><Badge tone={x.passed ? "ok" : "bad"}>{x.passed ? "pass" : "fail"}</Badge></Td><Td className="max-w-md truncate text-xs text-ink-400" >{x.detail}</Td></tr>)}
              </Table>
              <div className="px-5 py-3 text-xs text-ink-400">Probe rewards come from executing the packaged tests/test.sh natively; they are not Harbor runs (see Harbor Validation).</div>
            </Card>
          )}
          {tab === "trace" && (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Criterion → tests">
                <div className="space-y-3">
                  {Object.entries(c.traceability).map(([ac, ts]) => (
                    <div key={ac}><div className="flex items-center gap-2 text-sm font-medium"><Badge tone={ts.length ? "ok" : "bad"}>{ac}</Badge>{ts.length} tests</div>
                      <div className="mt-1 font-mono text-[11px] text-ink-400">{ts.map((t) => t.split("::").pop()).join(", ")}</div></div>
                  ))}
                </div>
              </Card>
              <Card title="Novelty, flakiness, reference solution">
                <KV rows={[["Novelty", <pre className="whitespace-pre-wrap font-mono text-xs">{JSON.stringify(c.novelty, null, 1)}</pre>], ["Flakiness", <pre className="whitespace-pre-wrap font-mono text-xs">{JSON.stringify(c.flakiness, null, 1)}</pre>], ["Reference", <pre className="whitespace-pre-wrap font-mono text-xs">{JSON.stringify(c.reference_solution, null, 1)}</pre>]]} />
              </Card>
            </div>
          )}
          {tab === "package" && detail.data && (
            <div className="grid gap-6 lg:grid-cols-3">
              <Card title="Files">
                <ul className="space-y-1 font-mono text-xs">
                  {detail.data.files.map((f) => <li key={f}><button className={`hover:text-brand-400 ${file === f ? "text-brand-400" : "text-ink-300"}`} onClick={() => setFile(f)}>{f}</button></li>)}
                </ul>
              </Card>
              <div className="space-y-6 lg:col-span-2">
                {file ? <Card title={file}>{fileData.data ? <Code max="40rem">{fileData.data.content}</Code> : <Loading />}</Card> : (
                  <>
                    <Card title="instruction.md (the only file the agent sees)">{detail.data.instruction ? <Markdown text={detail.data.instruction} /> : "—"}</Card>
                    <Card title="task.toml">{detail.data.task_toml && <Code>{detail.data.task_toml}</Code>}</Card>
                  </>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </Page>
  );
}
