import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Badge, Button, Card, Code, Empty, ErrorBox, inputCls, Loading, Page, Table, Td } from "../components/ui";
import { api } from "../lib/api";
import { num, when } from "../lib/format";
import { useApi } from "../lib/hooks";
import type { HarborRow, Task } from "../lib/types";

export default function Harbor() {
  const [p, setP] = useSearchParams();
  const tasks = useApi<Task[]>("/api/tasks");
  const taskId = p.get("task") || tasks.data?.[0]?.id || null;
  const rows = useApi<HarborRow[]>(taskId ? `/api/tasks/${taskId}/harbor-results` : null, 4000);
  const lint = useApi<{ content: string }>(taskId ? `/api/evidence/file?path=${encodeURIComponent(`${taskId}/harbor_lint.json`)}` : null);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const harbor = (rows.data ?? []).filter((r) => r.executor === "harbor");
  const native = (rows.data ?? []).filter((r) => r.executor !== "harbor");

  const validate = async () => {
    setErr(null); setMsg(null);
    try { await api.post(`/api/tasks/${taskId}/validate`); setMsg("Harbor nop + oracle validation started; results appear below as they finish."); }
    catch (e) { setErr((e as Error).message); }
  };
  const row = (r: HarborRow) => {
    const executed = r.reward !== null;
    return (
      <tr key={r.id}>
        <Td className="whitespace-nowrap text-ink-400">{when(r.ts)}</Td>
        <Td><Badge tone="muted">{r.agent}</Badge></Td>
        <Td>{num(r.reward, 6)}</Td>
        <Td>{r.expected}</Td>
        <Td>{executed ? <Badge tone={r.passed ? "ok" : "bad"}>{r.passed ? "matches" : "mismatch"}</Badge> : <Badge tone="warn">not executed</Badge>}</Td>
        <Td>{r.failure_class ? <Badge tone="bad">{r.failure_class}</Badge> : "—"}</Td>
        <Td className="max-w-md text-xs text-ink-400">{String(r.data.detail ?? r.data.logs_dir ?? "")}</Td>
      </tr>
    );
  };
  return (
    <Page title="Harbor Validation" subtitle="Harbor 0.25.x runs with the nop agent (must score 0.0) and the oracle agent (must score 1.0). A run that could not execute is recorded as not executed with its cause, never as a pass."
      actions={<>
        <select className={`${inputCls} w-64`} value={taskId ?? ""} onChange={(e) => setP({ task: e.target.value })}>
          {tasks.data?.map((t) => <option key={t.id} value={t.id}>{t.id}</option>)}
        </select>
        <Button kind="primary" disabled={!taskId} onClick={validate}>Run Harbor validation</Button>
      </>}>
      <ErrorBox error={err} />
      {msg && <div className="text-sm text-brand-400">{msg}</div>}
      {!taskId ? <Empty title="No packaged tasks yet" /> : rows.loading && !rows.data ? <Loading /> : (
        <>
          <Card title="Harbor runs (harbor run --agent nop|oracle)" pad={false}>
            <Table head={["Time", "Agent", "Reward", "Expected", "Result", "Failure class", "Detail"]} empty={!harbor.length}>{harbor.map(row)}</Table>
          </Card>
          <Card title="Native test.sh runs (same grader, executed without Docker — not Harbor)" pad={false}>
            <Table head={["Time", "Agent", "Reward", "Expected", "Result", "Failure class", "Detail"]} empty={!native.length}>{native.map(row)}</Table>
          </Card>
          <Card title="harbor lint (offline package check)">
            {lint.data ? <Code>{lint.data.content}</Code> : <div className="text-sm text-ink-400">{lint.error ?? "No lint output recorded."}</div>}
          </Card>
        </>
      )}
    </Page>
  );
}
