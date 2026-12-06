import { Fragment, useMemo, useState } from "react";
import { Badge, Card, Empty, ErrorBox, Loading, Page, Stat, Table, Tabs, Td } from "../components/ui";
import { useSelectedRun } from "../components/RunPicker";
import { useApi } from "../lib/hooks";
import type { Candidate } from "../lib/types";

export default function Discovery() {
  const { runId, picker } = useSelectedRun();
  const { data, error, loading } = useApi<Candidate[]>(runId ? `/api/runs/${runId}/candidates` : null, 4000);
  const [filter, setFilter] = useState<"all" | "certified" | "rejected" | "other">("all");
  const [open, setOpen] = useState<string | null>(null);
  const rows = useMemo(() => (data ?? []).filter((c) => filter === "all" || (filter === "other" ? !["certified", "rejected"].includes(c.status) : c.status === filter)), [data, filter]);
  const count = (s: string) => (data ?? []).filter((c) => c.status === s).length;
  return (
    <Page title="Task Discovery" subtitle="Every candidate the miner proposed, with its outcome. Rejections keep their reason and failure class, so the funnel is auditable." actions={picker}>
      <ErrorBox error={error} />
      {!runId ? <Empty title="No runs yet" /> : loading && !data ? <Loading /> : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat label="Candidates" value={data?.length ?? 0} />
            <Stat label="Certified" value={count("certified")} tone="ok" />
            <Stat label="Rejected" value={count("rejected")} tone={count("rejected") ? "bad" : undefined} />
            <Stat label="Repairs used" value={(data ?? []).reduce((a, c) => a + c.repairs, 0)} />
          </div>
          <Card title="Candidates" right={<Tabs value={filter} onChange={setFilter} tabs={[["all", "All"], ["certified", "Certified"], ["rejected", "Rejected"], ["other", "In progress"]]} />} pad={false}>
            <Table head={["Round", "Candidate", "Kind", "Status", "Failure class", "Repairs", "Reason"]} empty={!rows.length}>
              {rows.map((c) => (
                <Fragment key={c.id}>
                  <tr className="cursor-pointer hover:bg-ink-850" onClick={() => setOpen(open === c.id ? null : c.id)}>
                    <Td>{c.round}</Td>
                    <Td><div className="font-medium">{c.title}</div><div className="font-mono text-xs text-ink-400">{c.id}</div></Td>
                    <Td><Badge tone="muted">{c.kind}</Badge></Td>
                    <Td><Badge>{c.status}</Badge></Td>
                    <Td>{c.failure_class ? <Badge tone="bad">{c.failure_class}</Badge> : "—"}</Td>
                    <Td>{c.repairs}</Td>
                    <Td className="max-w-md text-xs text-ink-300">{c.rejection_reason ?? "—"}</Td>
                  </tr>
                  {open === c.id && (
                    <tr><td colSpan={7} className="bg-ink-950 px-6 py-4">
                      <pre className="scroll-thin max-h-80 overflow-auto font-mono text-xs text-ink-300">{JSON.stringify(c.data, null, 2)}</pre>
                    </td></tr>
                  )}
                </Fragment>
              ))}
            </Table>
          </Card>
        </>
      )}
    </Page>
  );
}
