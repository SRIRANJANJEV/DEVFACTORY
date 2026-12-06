export type Run = {
  id: string; created_at: string; updated_at: string; status: string; current_stage: string | null;
  repo_url: string; base_commit: string | null; config: Record<string, unknown>;
  summary: Record<string, unknown> | null; error: { error?: string; message?: string; failure_class?: string } | null;
  alive?: boolean; stages?: Stage[];
};
export type Stage = {
  run_id: string; name: string; status: string; started_at: string | null; finished_at: string | null;
  attempts: number; outputs: Record<string, unknown> | null; error: { message?: string } | null;
};
export type RunEvent = { id: number; run_id: string; ts: string; level: string; stage: string | null; kind: string; message: string; data: unknown };
export type Candidate = {
  run_id: string; id: string; round: number; kind: string; title: string; status: string;
  rejection_reason: string | null; failure_class: string | null; repairs: number; data: Record<string, unknown>;
};
export type Task = {
  id: string; run_id: string; candidate_id: string | null; title: string; kind: string; status: string;
  task_dir: string | null; certificate_path: string | null; mutation_score: number | null; origin: string; updated_at: string;
};
export type Gate = { gate: string; mandatory: boolean; passed: boolean; detail: string };
export type Probe = { name: string; kind: string; reward: number | null; expected: string; passed: boolean; detail: string };
export type Mutant = { id: string; file: string; line: number; operator: string; description: string; status: string; reward: number | null; failing_tests?: string[] };
export type Certificate = {
  task_id: string; candidate_id: string; created_at: string; base_commit: string;
  traceability: Record<string, string[]>; criteria_covered: number; criteria_total: number;
  novelty: Record<string, unknown>; mutation: { tool: string; total: number; killed: number; survived: number; invalid: number; timeouts: number; score: number; threshold: number; note?: string; sites_found?: number; sampled?: number };
  mutants: Mutant[]; probes: Probe[]; flakiness: Record<string, unknown>; diversity: unknown;
  reference_solution: Record<string, unknown>; gates: Gate[]; overall: string; rejection_reasons: string[]; headline: string;
};
export type HarborRow = {
  id: number; task_id: string; run_id: string | null; agent: string; executor: string; reward: number | null;
  expected: number; passed: number; failure_class: string | null; ts: string; data: Record<string, unknown>;
};
export type ComplianceRow = { rule_id: string; description: string; status: string; evidence: string; failure_reason: string; timestamp: string };
export type DoctorCheck = { name: string; status: string; detail: string };
