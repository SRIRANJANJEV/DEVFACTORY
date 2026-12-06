import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Page, Table, Tabs, Td } from "../components/ui";
import { duration, short, when } from "../lib/format";
import { useApi } from "../lib/hooks";
import type { Run } from "../lib/types";

const PAGE = 25;

export default function History() {
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const { data, error, loading } = useApi<{ items: Run[]; total: number }>(`/api/runs?limit=${PAGE}&offset=${offset}${status ? `&status=${status}` : ""}`, 8000);
  return (
    <Page title="Run History" subtitle="Every run with its configuration, outcome and failure classification."
      actions={<Tabs value={status} onChange={(v) => { setStatus(v); setOffset(0); }} tabs={[["", "All"], ["completed", "Completed"], ["running", "Running"], ["failed", "Failed"], ["interrupted", "Interrupted"], ["cancelled", "Cancelled"]]} />}>
      <ErrorBox error={error} />
      {loading && !data ? <Loading /> : !data?.items.length ? <Empty title="No runs match" /> : (
        <Card pad={false}>
          <Table head={["Run", "Status", "Mode", "Repository", "Base", "Target", "Outcome", "Started", "Duration"]}>
            {data.items.map((r) => (
              <tr key={r.id}>
                <Td mono><Link className="text-brand-400 hover:underline" to={`/factory?run=${r.id}`}>{r.id}</Link></Td>
                <Td><Badge>{r.status}</Badge></Td>
                <Td>{String(r.config.mode ?? "factory")} · {String(r.config.llm_mode ?? "")}</Td>
                <Td className="text-ink-300">{r.repo_url.replace("https://github.com/", "")}</Td>
                <Td mono>{short(r.base_commit)}</Td>
                <Td>{String(r.config.target ?? "—")}</Td>
                <Td className="max-w-xs text-xs">{r.error ? <span className="text-bad-400">{r.error.failure_class}: {r.error.message}</span> : String(r.summary?.outcome ?? "—")}</Td>
                <Td className="whitespace-nowrap text-ink-400">{when(r.created_at)}</Td>
                <Td>{duration(r.created_at, r.status === "running" ? null : r.updated_at)}</Td>
              </tr>
            ))}
          </Table>
          <div className="flex items-center justify-between px-5 py-3 text-xs text-ink-400">
            <span>{offset + 1}–{Math.min(offset + PAGE, data.total)} of {data.total}</span>
            <div className="flex gap-2"><Button disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}>Previous</Button><Button disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Next</Button></div>
          </div>
        </Card>
      )}
    </Page>
  );
}
