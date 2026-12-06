import { ProvidersCard } from "../components/Providers";
import { Badge, Card, Code, KV, Loading, Page, Table, Td } from "../components/ui";
import { useApi } from "../lib/hooks";
import type { DoctorCheck } from "../lib/types";

type S = Record<string, unknown> & { prompt_versions: Record<string, string>; api_key_configured: boolean };

export default function Settings() {
  const s = useApi<S>("/api/system/settings");
  const d = useApi<{ checks: DoctorCheck[]; ready_for: string[] }>("/api/system/doctor");
  const env = `# .env (server side; never committed, never copied into task packages)
ANTHROPIC_API_KEY=...            # or: ant auth login
DEVFACTORY_LLM_MODE=replay       # replay | record | live
DEVFACTORY_LLM_MODEL=claude-opus-5-5
DEVFACTORY_TOKEN_BUDGET=2000000
DEVFACTORY_DEFAULT_TARGET=5
DEVFACTORY_EXEC_TIMEOUT_SEC=900`;
  return (
    <Page title="Settings" subtitle="Connect an LLM provider and review the effective server configuration. Secrets are never returned by the API: only whether a key is configured.">
      <ProvidersCard />
      {!s.data ? <Loading /> : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="Effective configuration">
            <KV rows={Object.entries(s.data).filter(([k]) => k !== "prompt_versions").map(([k, v]) => [k, k === "api_key_configured" ? <Badge tone={v ? "ok" : "warn"}>{v ? "configured (hidden)" : "not configured"}</Badge> : <span className="font-mono text-xs">{String(v)}</span>])} />
          </Card>
          <div className="space-y-6">
            <Card title="Prompt registry" pad={false}>
              <Table head={["Prompt", "Version"]}>{Object.entries(s.data.prompt_versions).map(([k, v]) => <tr key={k}><Td mono>{k}</Td><Td>{v}</Td></tr>)}</Table>
            </Card>
            <Card title="How to change settings">
              <p className="mb-3 text-sm text-ink-300">Configuration is read from environment variables (or a server-side <code>.env</code>) at start-up, so a running factory never changes underneath you. Restart the API after editing.</p>
              <Code>{env}</Code>
            </Card>
          </div>
          <Card title="Doctor" className="lg:col-span-2" pad={false}>
            {d.data ? <Table head={["Check", "Status", "Detail"]}>{d.data.checks.map((c) => <tr key={c.name}><Td>{c.name}</Td><Td><Badge tone={c.status === "ok" ? "ok" : c.status === "warn" ? "warn" : "bad"}>{c.status}</Badge></Td><Td className="text-ink-300">{c.detail}</Td></tr>)}</Table> : <Loading />}
          </Card>
        </div>
      )}
    </Page>
  );
}
