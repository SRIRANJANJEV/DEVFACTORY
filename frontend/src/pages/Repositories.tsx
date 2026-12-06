import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, ErrorBox, Field, inputCls, Loading, Page, Table, Td } from "../components/ui";
import { api } from "../lib/api";
import { short, when } from "../lib/format";
import { useApi } from "../lib/hooks";

type Repo = { id: string; url: string; support_level: string; release_tag?: string; base_commit?: string; license?: string; language?: string; updated_at?: string; intel_path?: string };

export default function Repositories() {
  const repos = useApi<Repo[]>("/api/repositories");
  const [url, setUrl] = useState("https://github.com/pallets/click");
  const [check, setCheck] = useState<{ valid: boolean; repo_id?: string; reason?: string; adapter_support?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [acq, setAcq] = useState<Record<string, unknown> | null>(null);

  const validate = async () => { setErr(null); setCheck(await api.post("/api/repositories/validate", { url })); };
  const acquire = async () => {
    setErr(null); setBusy(true); setAcq(null);
    try { setAcq(await api.post("/api/repositories/acquire", { url })); repos.reload(); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <Page title="Repositories" subtitle="Allow-listed sources. Acquisition clones the repository, pins the latest stable release to a full commit hash, and requires the baseline suite to pass before anything is generated.">
      <Card title="Validate or acquire">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[24rem] flex-1"><Field label="GitHub URL"><input className={inputCls} value={url} onChange={(e) => setUrl(e.target.value)} /></Field></div>
          <Button onClick={validate}>Validate</Button>
          <Button kind="primary" disabled={busy} onClick={acquire}>{busy ? "Acquiring (runs baseline suite)…" : "Acquire + baseline"}</Button>
        </div>
        {check && <div className="mt-4 text-sm">{check.valid ? <span><Badge tone="ok">valid</Badge> {check.repo_id} · adapter {check.adapter_support}</span> : <span><Badge tone="bad">rejected</Badge> {check.reason}</span>}</div>}
        <div className="mt-3"><ErrorBox error={err} /></div>
        {acq && <div className="mt-3 text-sm text-ok-400">Acquired {String(acq.repo_id)} @ {String(acq.release_tag)} ({short(String(acq.base_commit))})</div>}
      </Card>
      <Card title="Supported repositories" pad={false}>
        {repos.loading ? <Loading /> : (
          <Table head={["Repository", "Adapter", "Release", "Base commit", "Licence", "Language", "Acquired", ""]}>
            {repos.data?.map((r) => (
              <tr key={r.id}>
                <Td><a className="text-brand-400 hover:underline" href={r.url} target="_blank" rel="noreferrer">{r.id}</a></Td>
                <Td><Badge tone={r.support_level === "verified" ? "ok" : "warn"}>{r.support_level}</Badge></Td>
                <Td>{r.release_tag ?? "—"}</Td>
                <Td mono>{r.base_commit ?? "—"}</Td>
                <Td>{r.license ?? "—"}</Td>
                <Td>{r.language ?? "—"}</Td>
                <Td className="text-ink-400">{when(r.updated_at)}</Td>
                <Td>{r.intel_path && <Link className="text-brand-400 hover:underline" to={`/intelligence?repo=${encodeURIComponent(r.id)}`}>intelligence →</Link>}</Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      <p className="text-xs text-ink-400">Experimental adapters (zod, jsoncpp) contain parsers and templates but have not been run end to end; the pipeline refuses them unless DEVFACTORY_ALLOW_EXPERIMENTAL_ADAPTERS=1.</p>
    </Page>
  );
}
