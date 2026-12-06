import { Link } from "react-router-dom";
import { Badge, Card, Empty, ErrorBox, Loading, Page, Stat, Table, Td } from "../components/ui";
import { num, pct, when } from "../lib/format";
import { useApi } from "../lib/hooks";
import type { DoctorCheck, Run } from "../lib/types";

type Overview = {
  total_runs: number; total_candidates: number; candidates_rejected: number; candidates_certified: number;
  tasks_generated: number; tasks_certified: number; harbor_runs: number; harbor_executed: number;
  harbor_success_rate: number | null; average_mutation_score: number | null; latest_run: Run | null;
  recent_activity: { run_id: string; ts: string; level: string; stage: string | null; message: string }[];
};

export default function Overview() {
  const { data, error, loading } = useApi<Overview>("/api/system/overview", 5000);
  const doctor = useApi<{ checks: DoctorCheck[]; ready_for: string[] }>("/api/system/doctor");
  return (
    <Page title="Overview" subtitle="Live state of the factory. Every number below is read from the run database and evidence on disk; nothing is estimated.">
      <ErrorBox error={error} />
      {loading && !data ? <Loading /> : data && (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat label="Factory runs" value={data.total_runs} hint={data.latest_run ? `latest: ${data.latest_run.status}` : "no runs yet"} />
            <Stat label="Candidates mined" value={data.total_candidates} hint={`${data.candidates_rejected} rejected · ${data.candidates_certified} certified`} />
            <Stat label="Tasks certified" value={data.tasks_certified} hint={`${data.tasks_generated} packaged`} tone={data.tasks_certified ? "ok" : undefined} />
            <Stat label="Avg mutation score" value={num(data.average_mutation_score, 3)} hint="diff-scoped, killed / valid mutants" />
            <Stat label="Harbor runs recorded" value={data.harbor_runs} hint={`${data.harbor_executed} actually executed`} tone={data.harbor_runs && !data.harbor_executed ? "warn" : undefined} />
            <Stat label="Harbor success rate" value={pct(data.harbor_success_rate)} hint={data.harbor_success_rate === null ? "no executed Harbor runs" : "executed runs matching expected reward"} />
          </div>
          <div className="grid gap-6 lg:grid-cols-3">
            <Card title="Latest run" className="lg:col-span-1">
              {data.latest_run ? (
                <div className="space-y-3 text-sm">
                  <div className="flex items-center justify-between"><Link className="font-mono text-brand-400 hover:underline" to={`/factory?run=${data.latest_run.id}`}>{data.latest_run.id}</Link><Badge>{data.latest_run.status}</Badge></div>
                  <div className="text-ink-300">{data.latest_run.repo_url}</div>
                  <div className="text-ink-400">stage: {data.latest_run.current_stage ?? "—"} · {when(data.latest_run.updated_at)}</div>
                  {data.latest_run.summary && <div className="text-ink-100">{String(data.latest_run.summary.outcome ?? "")}</div>}
                  {data.latest_run.error && <ErrorBox error={`${data.latest_run.error.failure_class ?? ""}: ${data.latest_run.error.message ?? ""}`} />}
                </div>
              ) : <Empty title="No runs yet"><Link className="text-brand-400" to="/new">Start a factory run</Link></Empty>}
            </Card>
            <Card title="Environment readiness" className="lg:col-span-2">
              {doctor.data ? (
                <div className="grid gap-2 sm:grid-cols-2">
                  {doctor.data.checks.map((c) => (
                    <div key={c.name} className="flex items-start gap-3 rounded-lg bg-ink-850 px-3 py-2">
                      <Badge tone={c.status === "ok" ? "ok" : c.status === "warn" ? "warn" : "bad"}>{c.status}</Badge>
                      <div className="min-w-0"><div className="text-sm font-medium">{c.name}</div><div className="truncate text-xs text-ink-400" title={c.detail}>{c.detail}</div></div>
                    </div>
                  ))}
                  <div className="text-xs text-ink-400 sm:col-span-2">Ready for: {doctor.data.ready_for.join(", ") || "nothing"}</div>
                </div>
              ) : <Loading what="Checking environment" />}
            </Card>
          </div>
          <Card title="Recent activity" pad={false}>
            <Table head={["Time", "Run", "Stage", "Level", "Message"]} empty={!data.recent_activity.length}>
              {data.recent_activity.map((e, i) => (
                <tr key={i}>
                  <Td className="whitespace-nowrap text-ink-400">{when(e.ts)}</Td>
                  <Td mono><Link className="text-brand-400 hover:underline" to={`/factory?run=${e.run_id}`}>{e.run_id}</Link></Td>
                  <Td>{e.stage ?? "—"}</Td>
                  <Td><Badge>{e.level}</Badge></Td>
                  <Td>{e.message}</Td>
                </tr>
              ))}
            </Table>
          </Card>
        </>
      )}
    </Page>
  );
}
