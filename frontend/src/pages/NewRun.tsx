import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useProviders } from "../components/Providers";
import { Badge, Button, Card, ErrorBox, Field, inputCls, Page } from "../components/ui";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import type { Run } from "../lib/types";

type Settings = { llm_model: string; llm_mode: string; token_budget: number; default_target: number; default_pool: number; max_rounds: number; max_repairs: number; exec_timeout_sec: number; api_key_configured: boolean };

export default function NewRun() {
  const nav = useNavigate();
  const s = useApi<Settings>("/api/system/settings");
  const prov = useProviders();
  const repos = useApi<{ id: string; url: string; support_level: string }[]>("/api/repositories");
  const [form, setForm] = useState<Record<string, string | number | boolean>>({});
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const d = s.data;
  const v = (k: string, dflt: string | number | boolean | undefined) => (form[k] ?? dflt ?? "") as string | number;
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [k]: e.target.type === "number" ? Number(e.target.value) : e.target.value }));

  const submit = async (mode: "factory" | "golden") => {
    setErr(null); setBusy(true);
    try {
      const body = {
        mode,
        repo_url: v("repo_url", "https://github.com/pallets/click"),
        target: v("target", d?.default_target), pool: v("pool", d?.default_pool),
        max_rounds: v("max_rounds", d?.max_rounds), max_repairs: v("max_repairs", d?.max_repairs),
        llm_provider: provider, llm_model: model, llm_mode: v("llm_mode", d?.llm_mode?.replace("LLMMode.", "")),
        token_budget: v("token_budget", d?.token_budget), exec_timeout_sec: v("exec_timeout_sec", d?.exec_timeout_sec),
        release_tag: (form.release_tag as string) || null, run_harbor: form.run_harbor !== false,
      };
      const run = await api.post<Run>("/api/runs", body);
      nav(`/factory?run=${run.id}`);
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  const mode = String(v("llm_mode", d?.llm_mode?.replace("LLMMode.", "")));
  const provider = String(form.llm_provider ?? "anthropic");
  const modelChoices = provider === "ollama" ? (prov.data?.ollama.models.map((m) => m.name) ?? []) : (prov.data?.anthropic.models ?? [d?.llm_model ?? "claude-opus-5-5"]);
  const model = String(form.llm_model && modelChoices.includes(String(form.llm_model)) ? form.llm_model : modelChoices[0] ?? "");
  const providerReady = provider === "ollama" ? !!prov.data?.ollama.reachable && modelChoices.length > 0 : !!prov.data?.anthropic.configured;
  return (
    <Page title="New Factory Run" subtitle="Configure a run. The pipeline mines a candidate pool, builds and challenges each task, and keeps only tasks that pass every TaskProof gate. It never pads the result with invalid tasks.">
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Run configuration" className="lg:col-span-2">
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label="Repository" hint="Only allow-listed repositories are accepted.">
              <select className={inputCls} value={String(v("repo_url", "https://github.com/pallets/click"))} onChange={set("repo_url")}>
                {repos.data?.map((r) => <option key={r.id} value={r.url}>{r.id} ({r.support_level})</option>)}
              </select>
            </Field>
            <Field label="Release tag" hint="Empty = latest stable release."><input className={inputCls} placeholder="latest stable" value={String(form.release_tag ?? "")} onChange={set("release_tag")} /></Field>
            <Field label="Target certified tasks"><input type="number" min={1} max={20} className={inputCls} value={v("target", d?.default_target)} onChange={set("target")} /></Field>
            <Field label="Candidate pool per round"><input type="number" min={1} max={40} className={inputCls} value={v("pool", d?.default_pool)} onChange={set("pool")} /></Field>
            <Field label="Max discovery rounds"><input type="number" min={1} max={10} className={inputCls} value={v("max_rounds", d?.max_rounds)} onChange={set("max_rounds")} /></Field>
            <Field label="Max repairs per candidate"><input type="number" min={0} max={5} className={inputCls} value={v("max_repairs", d?.max_repairs)} onChange={set("max_repairs")} /></Field>
            <Field label="LLM mode" hint="replay never calls the provider; a missing cassette stops the run.">
              <select className={inputCls} value={mode} onChange={set("llm_mode")}>
                <option value="replay">replay (cassettes, no API key)</option>
                <option value="record">record (live calls, saved as cassettes)</option>
                <option value="live">live (not recorded)</option>
              </select>
            </Field>
            <Field label="LLM provider" hint={providerReady || mode === "replay" ? undefined : "Not connected - see Settings."}>
              <select className={inputCls} value={provider} onChange={(e) => setForm((f) => ({ ...f, llm_provider: e.target.value, llm_model: "" }))}>
                <option value="anthropic">Anthropic {prov.data?.anthropic.configured ? "(key set)" : "(no key)"}</option>
                <option value="ollama">Ollama local {prov.data?.ollama.reachable ? `(${prov.data.ollama.models.length} models)` : "(not running)"}</option>
              </select>
            </Field>
            <Field label="Model">
              <select className={inputCls} value={model} onChange={set("llm_model")} disabled={!modelChoices.length}>
                {!modelChoices.length && <option value="">no models detected</option>}
                {modelChoices.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
            </Field>
            <Field label="Token budget"><input type="number" className={inputCls} value={v("token_budget", d?.token_budget)} onChange={set("token_budget")} /></Field>
            <Field label="Execution timeout (s)"><input type="number" className={inputCls} value={v("exec_timeout_sec", d?.exec_timeout_sec)} onChange={set("exec_timeout_sec")} /></Field>
            <label className="flex items-center gap-2 text-sm text-ink-300 sm:col-span-2">
              <input type="checkbox" checked={form.run_harbor !== false} onChange={(e) => setForm((f) => ({ ...f, run_harbor: e.target.checked }))} />
              Run Harbor nop / oracle validation after packaging (needs Docker; otherwise recorded as not executed)
            </label>
          </div>
          <div className="mt-6 flex flex-wrap gap-3">
            <Button kind="primary" disabled={busy || !d} onClick={() => submit("factory")}>Start factory run</Button>
            <Button disabled={busy} onClick={() => submit("golden")}>Run golden (human-authored) task</Button>
          </div>
          <div className="mt-4"><ErrorBox error={err} /></div>
        </Card>
        <Card title="Before you start">
          <ul className="space-y-3 text-sm text-ink-300">
            <li className="flex gap-2"><Badge tone={providerReady ? "ok" : "warn"}>{providerReady ? "connected" : "not connected"}</Badge> Live and record modes need a connected provider: an Anthropic key or a running Ollama with a model. <Link className="text-brand-400" to="/settings">Connect in Settings</Link>.</li>
            <li>Replay mode needs cassettes recorded by an earlier record run with identical prompts and inputs.</li>
            <li>The golden run exercises the full pipeline with a human-authored task; it is labelled as such in compliance (R1).</li>
            <li>One run executes at a time so execution budgets stay predictable.</li>
          </ul>
        </Card>
      </div>
    </Page>
  );
}
