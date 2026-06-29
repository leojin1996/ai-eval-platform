import type { AuthStatus, EvalSet, CaseRow, Target, TargetDetail, RunStatus, RunCaseRow, RunListItem, NewRun, Repo, LogSourceCfg, ManualEvalEntry, CompareResult, ModelCatalog, MonitoringResponse, AppSettings, AppSettingsUpdate, AnalyzeRunRequest, RunOut, UserAccount, UserCreate, UserUpdate } from "./types";

const BASE = "/api";
export const AUTH_INVALID_EVENT = "ai-eval-auth-invalid";

async function authFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const requestInit: RequestInit = {
    ...init,
    credentials: "same-origin",
    headers: init?.headers ? new Headers(init.headers) : undefined,
  };

  const response = await fetch(input, requestInit);
  if (response.status === 401) {
    window.dispatchEvent(new Event(AUTH_INVALID_EVENT));
  }
  return response;
}

async function unwrap<T>(r: Response): Promise<T> {
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return (await r.json()) as T;
}
function postJSON<T>(path: string, body: unknown): Promise<T> {
  return authFetch(`${BASE}${path}`, { method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify(body) }).then(unwrap<T>);
}
function patchJSON<T>(path: string, body: unknown): Promise<T> {
  return authFetch(`${BASE}${path}`, { method: "PATCH", headers: { "content-type": "application/json" },
    body: JSON.stringify(body) }).then(unwrap<T>);
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

export const api = {
  me: () => authFetch(`${BASE}/auth/me`).then(unwrap<AuthStatus>),
  login: (username: string, password: string) =>
    postJSON<AuthStatus>("/auth/login", { username, password }),
  logout: () => postJSON<{ ok: boolean }>("/auth/logout", {}),
  listUsers: () => authFetch(`${BASE}/users`).then(unwrap<UserAccount[]>),
  createUser: (body: UserCreate) => postJSON<UserAccount>("/users", body),
  updateUser: (id: number, body: UserUpdate) => patchJSON<UserAccount>(`/users/${id}`, body),
  listEvalSets: () => authFetch(`${BASE}/eval-sets`).then(unwrap<EvalSet[]>),
  uploadEvalSet: (name: string, file: File, description = "") => {
    const fd = new FormData(); fd.append("name", name); fd.append("file", file);
    if (description.trim()) fd.append("description", description.trim());
    return authFetch(`${BASE}/eval-sets`, { method: "POST", body: fd }).then(unwrap<EvalSet>);
  },
  createManualEvalSet: (name: string, entries: ManualEvalEntry[]) =>
    postJSON<EvalSet>("/eval-sets/manual", { name, entries }),
  deleteEvalSet: (id: number) => authFetch(`${BASE}/eval-sets/${id}`, { method: "DELETE" }).then(unwrap<{ok: boolean}>),
  listCases: (id: number) => authFetch(`${BASE}/eval-sets/${id}/cases`).then(unwrap<CaseRow[]>),
  listTargets: () => authFetch(`${BASE}/targets`).then(unwrap<Target[]>),
  getTarget: (id: number) => authFetch(`${BASE}/targets/${id}`).then(unwrap<TargetDetail>),
  createTarget: (cfg: Record<string, unknown>) => postJSON<{ id: number }>("/targets", cfg),
  updateTarget: (id: number, cfg: Record<string, unknown>) => patchJSON<{ id: number }>(`/targets/${id}`, cfg),
  deleteTarget: (id: number) => authFetch(`${BASE}/targets/${id}`, { method: "DELETE" }).then(unwrap<{ ok: boolean }>),
  listModels: () => authFetch(`${BASE}/models`).then(unwrap<ModelCatalog>),
  createRun: (body: NewRun) => postJSON<{ run_id: number; status: string }>("/runs", body),
  listRuns: () => authFetch(`${BASE}/runs`).then(unwrap<RunListItem[]>),
  getMonitoring: (rangeDays = 7, groupBy = "target") =>
    authFetch(`${BASE}/monitoring?range_days=${rangeDays}&group_by=${encodeURIComponent(groupBy)}`).then(unwrap<MonitoringResponse>),
  getRun: (id: number) => authFetch(`${BASE}/runs/${id}`).then(unwrap<RunStatus>),
  getRunCases: (id: number) => authFetch(`${BASE}/runs/${id}/cases`).then(unwrap<RunCaseRow[]>),
  getReportBlob: async (id: number, format: "html" | "md" | "json") => {
    const response = await authFetch(`${BASE}/runs/${id}/report?format=${format}`);
    if (!response.ok) throw new Error(`${response.status} ${await response.text()}`);
    const text = await response.text();
    const types: Record<typeof format, string> = {
      html: "text/html;charset=utf-8",
      md: "text/markdown;charset=utf-8",
      json: "application/json;charset=utf-8",
    };
    return new Blob([text], { type: types[format] });
  },
  listRepos: () => authFetch(`${BASE}/repos`).then(unwrap<Repo[]>),
  createRepo: (body: { name?: string; source_type?: "git" | "local"; git_url?: string; branch?: string;
    local_path?: string; log_source: LogSourceCfg }) =>
    postJSON<Repo>("/repos", body),
  cloneRepo: (id: number) => postJSON<Repo>(`/repos/${id}/clone`, {}),
  deleteRepo: (id: number) => authFetch(`${BASE}/repos/${id}`, { method: "DELETE" }).then(unwrap<{ ok: boolean }>),
  analyzeRun: (id: number, body: AnalyzeRunRequest = {}) =>
    postJSON<{ run_id: number; analysis_status: string }>(`/runs/${id}/analyze`, body),
  cancelRun: (id: number) => postJSON<RunOut>(`/runs/${id}/cancel`, {}),
  rerunRun: (id: number) => postJSON<RunOut>(`/runs/${id}/rerun`, {}),
  deleteRun: (id: number) => authFetch(`${BASE}/runs/${id}`, { method: "DELETE" }).then(unwrap<{ ok: boolean }>),
  compareRuns: (runA: number, runB: number) => authFetch(`${BASE}/runs/${runA}/compare/${runB}`).then(unwrap<CompareResult>),
  getSettings: () => authFetch(`${BASE}/settings`).then(unwrap<AppSettings>),
  updateSettings: (body: AppSettingsUpdate) =>
    authFetch(`${BASE}/settings`, { method: "PUT", headers: { "content-type": "application/json" },
      body: JSON.stringify(body) }).then(unwrap<AppSettings>),
};
