import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "../lib/hooks";
import type { Run } from "../lib/types";
import { inputCls } from "./ui";

/** Selects a run via ?run=, defaulting to the latest. Keeps the choice in the URL so a refresh restores it. */
export function useSelectedRun() {
  const [params, setParams] = useSearchParams();
  const runs = useApi<{ items: Run[] }>("/api/runs?limit=100", 10000);
  const runId = params.get("run") || runs.data?.items[0]?.id || null;
  useEffect(() => {
    if (!params.get("run") && runs.data?.items[0]) setParams({ run: runs.data.items[0].id }, { replace: true });
  }, [runs.data, params, setParams]);
  const picker = (
    <select className={`${inputCls} w-80`} value={runId ?? ""} onChange={(e) => setParams({ run: e.target.value })}>
      {!runs.data?.items.length && <option value="">no runs yet</option>}
      {runs.data?.items.map((r) => <option key={r.id} value={r.id}>{r.id} · {r.status}</option>)}
    </select>
  );
  return { runId, picker, runs: runs.data?.items ?? [], loading: runs.loading };
}
