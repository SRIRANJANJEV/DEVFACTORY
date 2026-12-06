import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorBox, KV, Loading, Page } from "../components/ui";
import { useSelectedRun } from "../components/RunPicker";
import { api } from "../lib/api";
import { duration, short, when } from "../lib/format";
import { useApi, useRunStream } from "../lib/hooks";
import type { Run, Task } from "../lib/types";

const STAGES = ["acquire", "intel", "factory", "select", "package", "validate", "report"];
const LABEL: Record<string, string> = { acquire: "Acquire + baseline", intel: "Repository intelligence", factory: "Discover · build · TaskProof", select: "Diversity selection", package: "Harbor packaging", validate: "Harbor validation", report: "Evidence + compliance" };

export default function Factory() {
  const { runId, picker } = useSelectedRun();
  const run = useApi<Run>(runId ? `/api/runs/${runId}` : null, 3000);
  const tasks = useApi<Task[]>(runId ? `/api/runs/${runId}/tasks` : null, 5000);
  const { events, connected, finished } = useRunStream(runId);
  const [err, setErr] = useState<string | null>(null);
  const [levels, setLevels] = useState<string[]>(["info", "warning", "error"]);
  const logRef = useRef<HTMLDivElement>(null);
  const shown = useMemo(() => events.filter((e) => levels.includes(e.level)), [events, levels]);
  useEffect(() => { logRef.current?.scrollTo({ top: logRef.current.scrollHeight }); }, [shown.length]);
  useEffect(() => { if (finished) run.reload(); }, [finished]); // eslint-disable-line react-hooks/exhaustive-deps

  const act = async (a: "pause" | "resume" | "cancel") => {
    setErr(null);
    try { await api.post(`/api/runs/${runId}/${a}`); run.reload(); } catch (e) { setErr((e as Error).message); }
  };
  const r = run.data;
  const stageMap = Object.fromEntries((r?.stages ?? []).map((s) => [s.name, s]));
  return (
    <Page title="Task Factory" subtitle="Live pipeline view. Events stream from the server and resume from the last event after a refresh; runs interrupted by a restart can be resumed from their last verified stage." actions={picker}>
      {!runId ? <Empty title="No runs yet"><Link className="text-brand-400" to="/new">Start one</Link></Empty> : !r ? <Loading /> : (
        <>
          <Card title={<span className="normal-case tracking-normal">Run <span className="font-mono">{r.id}</span></span>} right={
            <div className="flex items-center gap-2">
              <Badge>{r.status}</Badge>
              {r.alive && r.status === "running" && <Button onClick={() => act("pause")}>Pause</Button>}
              {(r.status === "paused" || r.status === "interrupted" || r.status === "failed" || r.status === "cancelled") && <Button onClick={() => act("resume")}>Resume</Button>}
              {r.alive && <Button kind="danger" onClick={() => act("cancel")}>Cancel</Button>}
            </div>}>
            <div className="grid gap-6 lg:grid-cols-2">
              <KV rows={[
                ["Repository", r.repo_url], ["Base commit", <span className="font-mono text-xs">{r.base_commit ?? "—"}</span>],
                ["Mode", `${String(r.config.mode ?? "factory")} · LLM ${String(r.config.llm_mode ?? "")}`],
                ["Target / pool", `${String(r.config.target)} certified from pools of ${String(r.config.pool)}`],
                ["Created", when(r.created_at)], ["Elapsed", duration(r.created_at, ["running", "paused"].includes(r.status) ? null : r.updated_at)],
              ]} />
              <div>
                {r.summary && <div className="rounded-lg bg-ink-850 p-4 text-sm"><div className="font-medium text-white">{String(r.summary.outcome ?? "")}</div><pre className="mt-2 whitespace-pre-wrap font-mono text-xs text-ink-300">{JSON.stringify(r.summary, null, 1)}</pre></div>}
                {r.error && <ErrorBox error={`${r.error.failure_class ?? r.error.error}: ${r.error.message}`} />}
                <ErrorBox error={err} />
              </div>
            </div>
          </Card>
          <Card title="Pipeline">
            <ol className="grid gap-3 md:grid-cols-7">
              {STAGES.map((n, i) => {
                const s = stageMap[n];
                const st = s?.status ?? "pending";
                const ring = st === "completed" ? "ring-ok-400/40" : st === "running" ? "ring-brand-400/60 animate-pulse" : st === "failed" ? "ring-bad-400/50" : "ring-ink-700";
                return (
                  <li key={n} className={`rounded-lg bg-ink-850 p-3 ring-1 ${ring}`}>
                    <div className="text-[10px] uppercase tracking-wider text-ink-400">Stage {i + 1}</div>
                    <div className="mt-1 text-sm font-medium">{LABEL[n]}</div>
                    <div className="mt-2 flex items-center justify-between"><Badge>{st}</Badge><span className="text-[11px] text-ink-400">{s?.started_at ? duration(s.started_at, s.finished_at) : ""}</span></div>
                    {s?.error?.message && <div className="mt-2 line-clamp-3 text-[11px] text-bad-400" title={s.error.message}>{s.error.message}</div>}
                  </li>
                );
              })}
            </ol>
          </Card>
          <div className="grid gap-6 lg:grid-cols-3">
            <Card title="Live event log" className="lg:col-span-2" right={
              <div className="flex items-center gap-3 text-xs text-ink-400">
                {["debug", "info", "warning", "error"].map((l) => (
                  <label key={l} className="flex items-center gap-1"><input type="checkbox" checked={levels.includes(l)} onChange={(e) => setLevels((x) => e.target.checked ? [...x, l] : x.filter((y) => y !== l))} />{l}</label>
                ))}
                <span className={`h-2 w-2 rounded-full ${connected ? "bg-ok-400" : "bg-ink-600"}`} title={connected ? "streaming" : "not streaming"} />
              </div>} pad={false}>
              <div ref={logRef} className="scroll-thin h-[28rem] overflow-y-auto bg-ink-950 p-4 font-mono text-xs leading-relaxed">
                {shown.length === 0 ? <div className="text-ink-400">No events yet.</div> : shown.map((e) => (
                  <div key={e.id} className={e.level === "error" ? "text-bad-400" : e.level === "warning" ? "text-warn-400" : "text-ink-300"}>
                    <span className="text-ink-600">{new Date(e.ts).toLocaleTimeString()}</span> <span className="text-brand-400">[{e.stage ?? "-"}]</span> {e.message}
                  </div>
                ))}
              </div>
            </Card>
            <Card title="Tasks from this run">
              {tasks.data?.length ? (
                <ul className="space-y-3">
                  {tasks.data.map((t) => (
                    <li key={t.id} className="rounded-lg bg-ink-850 p-3">
                      <div className="flex items-center justify-between"><Link className="font-mono text-sm text-brand-400 hover:underline" to={`/taskproof?task=${t.id}`}>{t.id}</Link><Badge>{t.status}</Badge></div>
                      <div className="mt-1 text-xs text-ink-300">{t.title}</div>
                      <div className="mt-1 text-[11px] text-ink-400">origin {t.origin} · mutation {t.mutation_score ?? "—"} · {short(t.candidate_id, 24)}</div>
                    </li>
                  ))}
                </ul>
              ) : <div className="text-sm text-ink-400">No tasks packaged yet.</div>}
            </Card>
          </div>
        </>
      )}
    </Page>
  );
}
