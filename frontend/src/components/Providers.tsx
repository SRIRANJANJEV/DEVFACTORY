import { useState } from "react";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { Badge, Button, Card, ErrorBox, Field, inputCls, Table, Td } from "./ui";

export type OllamaModel = { name: string; size_gb: number; family: string | null; parameters: string | null };
export type Providers = {
  anthropic: { configured: boolean; models: string[]; needs_key: boolean };
  ollama: { reachable: boolean; host: string; models: OllamaModel[]; error?: string; needs_key: boolean };
};

export const useProviders = () => useApi<Providers>("/api/system/providers", 15000);

/** Connect LLM providers: paste an API key (stored server-side in .env, never shown again) or use local Ollama. */
export function ProvidersCard() {
  const p = useProviders();
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const save = async () => {
    setBusy(true); setErr(null); setMsg(null);
    try { await api.post("/api/system/api-key", { provider: "anthropic", api_key: key }); setKey(""); setMsg("Key saved to the server's .env. It will not be shown again."); p.reload(); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const remove = async () => {
    setErr(null); setMsg(null);
    try { await fetch("/api/system/api-key/anthropic", { method: "DELETE" }); setMsg("Key removed."); p.reload(); }
    catch (e) { setErr((e as Error).message); }
  };

  const a = p.data?.anthropic;
  const o = p.data?.ollama;
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title="Anthropic (API key)" right={a && <Badge tone={a.configured ? "ok" : "warn"}>{a.configured ? "key configured" : "no key"}</Badge>}>
        <div className="space-y-4">
          <Field label={a?.configured ? "Replace API key" : "API key"} hint="Stored only in the server's .env file. Never returned by the API, written to logs or copied into task packages.">
            <input type="password" autoComplete="off" className={inputCls} placeholder="sk-ant-…" value={key} onChange={(e) => setKey(e.target.value)} />
          </Field>
          <div className="flex gap-2">
            <Button kind="primary" disabled={busy || key.trim().length < 20} onClick={save}>Save key</Button>
            {a?.configured && <Button kind="danger" onClick={remove}>Remove key</Button>}
          </div>
          {msg && <div className="text-sm text-ok-400">{msg}</div>}
          <ErrorBox error={err} />
          <div className="text-xs text-ink-400">Models: {a?.models.join(", ")}</div>
        </div>
      </Card>
      <Card title="Ollama (local models)" right={o && <Badge tone={o.reachable ? (o.models.length ? "ok" : "warn") : "bad"}>{o.reachable ? `${o.models.length} models` : "not running"}</Badge>} pad={false}>
        {!o ? <div className="p-5 text-sm text-ink-400">Detecting…</div> : !o.reachable ? (
          <div className="space-y-2 p-5 text-sm text-ink-300">
            <div>{o.error}</div>
            <div className="text-xs text-ink-400">Install from ollama.com, run <code>ollama serve</code>, pull a coding model (e.g. <code>ollama pull qwen2.5-coder:14b</code>), then <button className="text-brand-400 hover:underline" onClick={p.reload}>check again</button>.</div>
          </div>
        ) : o.models.length === 0 ? (
          <div className="p-5 text-sm text-ink-300">Ollama is running at {o.host} but has no models. Run <code>ollama pull qwen2.5-coder:14b</code>.</div>
        ) : (
          <Table head={["Model", "Family", "Parameters", "Size"]}>
            {o.models.map((m) => <tr key={m.name}><Td mono>{m.name}</Td><Td>{m.family ?? "—"}</Td><Td>{m.parameters ?? "—"}</Td><Td>{m.size_gb} GB</Td></tr>)}
          </Table>
        )}
        {o?.reachable && <div className="px-5 py-3 text-xs text-ink-400">No key needed; prompts and code stay on this machine. Small models often fail the JSON and test-quality gates, and failing tasks are rejected rather than shipped.</div>}
      </Card>
    </div>
  );
}
