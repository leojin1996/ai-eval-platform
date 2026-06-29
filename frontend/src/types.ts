export interface EvalSet { id: number; name: string; case_count: number; description?: string | null; created_at?: string | null }
export interface ManualEvalEntry { input_prompt: string; expected_output: string }
export interface CaseRow { external_id: string; question: string; golden_answer?: string | null;
  dimensions?: string[] | null; metadata: Record<string, unknown> }
export interface Target { id: number; name: string; base_url: string; endpoint_path: string;
  auth_type?: "bearer" | "header" | "none"; auth_source?: "direct" | "env" | "none";
  token_env?: string | null; token_masked?: string | null }
export interface TargetDetail extends Target {
  method?: "POST" | "GET";
  request_template?: Record<string, unknown>;
  response_extractor?: Record<string, unknown>;
}
export interface JudgeConfig { provider_model: string; temperature?: number; api_key_env?: string | null;
  api_base?: string | null; prompt_version?: string; instructions?: string | null }
export interface ModelCatalog { default_judge_model: string; default_analysis_model: string; models: string[] }
export interface TargetUsage { prompt_tokens?: number; completion_tokens?: number; total_tokens?: number; llm_calls?: number }
export interface RunSummary { total?: number; completed?: number; progress_pct?: number;
  last_completed_id?: string; judged?: number; passed?: number; errors?: number;
  error?: string;
  pass_rate?: number; dimension_avg?: Record<string, number>; latency_p95_ms?: number | null;
  target_usage?: TargetUsage }
export interface AnalysisSummary { summary?: string; fixes?: Record<string, unknown>[]; analyzed?: number; error?: string }
export interface RunStatus { id: number; status: string; cancel_requested?: boolean;
  judge_provider?: string | null;
  judge_model?: string | null; judge_prompt_version?: string | null; summary: RunSummary;
  target_name?: string | null; eval_set_name?: string | null;
  repo_id?: number | null; repo_name?: string | null; repo_branch?: string | null;
  started_at?: string | null; finished_at?: string | null;
  analysis_status?: string; analysis_summary?: AnalysisSummary }
export interface DimScore { dimension: string; score: number; rationale: string }
export interface Evidence { kind: "code" | "log"; ref: string; note?: string }
export interface Diagnosis { root_cause: string; evidence: Evidence[]; suggested_fix?: string; confidence?: number }
export interface RunCaseRow { external_id: string; answer?: string | null; latency_ms?: number | null;
  error?: string | null; overall_score?: number | null; passed?: boolean | null;
  scores: DimScore[]; judge_rationale?: string | null; failure_record: Record<string, unknown>;
  target_usage?: TargetUsage;
  question?: string | null; golden_answer?: string | null;
  diagnosis?: Diagnosis | null }
export interface RunListItem { id: number; status: string; judge_provider_model: string;
  target_config_id?: number | null; eval_set_id?: number | null;
  repo_id?: number | null; repo_name?: string | null; repo_branch?: string | null;
  target_name?: string | null; eval_set_name?: string | null;
  pass_rate?: number | null; started_at?: string | null }
export interface MonitoringMetrics { run_count: number; case_count: number; active_runs: number;
  error_count: number; error_rate: number; avg_pass_rate?: number | null;
  avg_score?: number | null; latency_p95_ms?: number | null;
  target_prompt_tokens: number; target_completion_tokens: number; target_tokens_total: number;
  input_tokens_total: number; output_tokens_total: number; llm_call_count: number; tools_called_total: number }
export interface MonitoringSeriesPoint extends MonitoringMetrics { bucket: string }
export interface MonitoringGroup { key: string; label: string; run_count: number; case_count: number;
  error_rate: number; avg_pass_rate?: number | null; latency_p95_ms?: number | null;
  target_tokens_total: number; llm_call_count: number; tools_called_total: number }
export interface MonitoringResponse { range_days: number; group_by: string; summary: MonitoringMetrics;
  series: MonitoringSeriesPoint[]; groups: MonitoringGroup[] }
export interface LogSourceCfg { type: "local_dir" | "http" | "none";
  path?: string | null; url?: string | null; headers?: Record<string, string> }
export interface Repo { id: number; name?: string | null; source_type?: "git" | "local"; git_url: string;
  branch?: string | null; local_path?: string | null;
  clone_status: string; commit_sha?: string | null; clone_error?: string | null; log_source?: LogSourceCfg | null }
export interface NewRun { eval_set_id: number; target_config_id: number; judge: JudgeConfig;
  repo_id?: number | null; concurrency?: number; pass_threshold?: number; auto_analyze?: boolean;
  analysis_model?: string | null; analysis_prompt?: string | null; analysis_locale?: "en" | "zh" }
export interface AnalyzeRunRequest {
  repo_id?: number | null;
  analysis_model?: string | null;
  analysis_prompt?: string | null;
  analysis_locale?: "en" | "zh";
  force?: boolean;
}

export interface RunOut {
  run_id: number;
  status: string;
}

export interface CurrentUser {
  id: number;
  username: string;
  is_admin: boolean;
}

export interface AuthStatus {
  auth_enabled: boolean;
  user: CurrentUser | null;
}

export interface UserAccount {
  id: number;
  username: string;
  is_admin: boolean;
  is_active: boolean;
  created_at: string | null;
}

export interface UserCreate {
  username: string;
  password: string;
  is_admin?: boolean;
  is_active?: boolean;
}

export interface UserUpdate {
  password?: string;
  is_admin?: boolean;
  is_active?: boolean;
}

export interface CompareRunInfo {
  id: number;
  status: string;
  target_name: string | null;
  eval_set_name: string | null;
  pass_rate: number | null;
  passed: number | null;
  total: number | null;
  finished_at: string | null;
}

export interface CompareCaseDiff {
  external_id: string;
  status: 'improved' | 'regressed' | 'stable_pass' | 'stable_fail' | 'only_a' | 'only_b' | 'both_error';
  score_a: number | null;
  score_b: number | null;
  score_delta: number | null;
  rationale_a: string | null;
  rationale_b: string | null;
}

export interface CompareResult {
  run_a: CompareRunInfo;
  run_b: CompareRunInfo;
  delta_pass_rate: number;
  improved: number;
  regressed: number;
  stable_pass: number;
  stable_fail: number;
  cases: CompareCaseDiff[];
}

export interface SystemInfo {
  database_url: string;
  redis_url: string;
  judge_api_key_configured: boolean;
}

export interface AppSettings {
  judge_llm_model: string;
  analyze_llm_model: string;
  pass_threshold: number;
  judge_api_key_env: string;
  llm_api_base: string | null;
  run_job_timeout: number;
  analyze_job_timeout: number;
  target_request_timeout: number;
  analyze_concurrency: number;
  system: SystemInfo;
}

export type AppSettingsUpdate = Partial<Omit<AppSettings, "system">>;
