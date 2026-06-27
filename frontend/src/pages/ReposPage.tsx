import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { LogSourceCfg, Repo } from "../types";
import { Badge, Button, Field, ListCard, PageTopbar, Select, StatusPill } from "../components/ui";
import { useI18n } from "../i18n";
import type { TransKey } from "../i18n";

const TERMINAL = new Set(["ready", "failed"]);

type TFn = (key: TransKey, params?: Record<string, string | number>) => string;

function cloneTone(status: string): "run" | "ok" | "err" | "pending" | "dim" {
  if (status === "ready") return "ok";
  if (status === "failed") return "err";
  if (status === "pending") return "pending";
  if (status === "cloning") return "run";
  return "dim";
}

function logSourceLabel(source: Repo["log_source"], t: TFn): string {
  if (source?.type === "local_dir") return t("repos.logFileLabel");
  if (source?.type === "http") return t("repos.logHttpLabel");
  return t("repos.logStdoutLabel");
}

export function ReposPage() {
  const { t } = useI18n();
  const [repos, setRepos] = useState<Repo[]>([]);
  const [name, setName] = useState("");
  const [sourceType, setSourceType] = useState<"git" | "local">("git");
  const [gitUrl, setGitUrl] = useState("");
  const [localPath, setLocalPath] = useState("");
  const [branch, setBranch] = useState("main");
  const [logType, setLogType] = useState<LogSourceCfg["type"]>("none");
  const [logPath, setLogPath] = useState("");
  const [logUrl, setLogUrl] = useState("");
  const [logHeaders, setLogHeaders] = useState("");
  const [err, setErr] = useState("");
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  function stopPolling() {
    if (intervalRef.current !== null) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
  }

  function startPollingIfNeeded(list: Repo[]) {
    const hasActiveClone = list.some((repo) => !TERMINAL.has(repo.clone_status));
    if (!hasActiveClone) {
      stopPolling();
      return;
    }
    if (intervalRef.current !== null) return;
    intervalRef.current = setInterval(() => {
      api.listRepos().then((updated) => {
        setRepos(updated);
        if (updated.every((repo) => TERMINAL.has(repo.clone_status))) stopPolling();
      }).catch(() => {});
    }, 2000);
  }

  function refresh() {
    api.listRepos().then((list) => {
      setRepos(list);
      startPollingIfNeeded(list);
    }).catch(() => {});
  }

  useEffect(() => {
    refresh();
    return () => stopPolling();
  }, []);

  function buildLogSource(): LogSourceCfg {
    if (logType === "local_dir") return { type: "local_dir", path: logPath };
    if (logType === "http") {
      let headers: Record<string, string> = {};
      try {
        if (logHeaders.trim()) headers = JSON.parse(logHeaders);
      } catch {
        headers = {};
      }
      return { type: "http", url: logUrl, headers };
    }
    return { type: "none" };
  }

  function resetForm() {
    setName("");
    setSourceType("git");
    setGitUrl("");
    setLocalPath("");
    setBranch("main");
    setLogType("none");
    setLogPath("");
    setLogUrl("");
    setLogHeaders("");
    setErr("");
  }

  async function addRepo() {
    setErr("");
    try {
      await api.createRepo({
        name: name || undefined,
        source_type: sourceType,
        ...(sourceType === "local"
          ? { local_path: localPath }
          : { git_url: gitUrl, branch }),
        log_source: buildLogSource(),
      });
      resetForm();
      refresh();
    } catch (e) {
      setErr(String(e));
    }
  }

  async function retryClone(repoId: number) {
    setErr("");
    try {
      const updated = await api.cloneRepo(repoId);
      setRepos((current) => current.map((repo) => repo.id === repoId ? updated : repo));
      startPollingIfNeeded([updated]);
    } catch (e) {
      setErr(String(e));
    }
  }

  async function deleteRepo(repo: Repo) {
    const label = repo.name || repo.git_url;
    if (!window.confirm(t("repos.confirmDelete", { label }))) return;
    setErr("");
    try {
      await api.deleteRepo(repo.id);
      refresh();
    } catch (e) {
      setErr(String(e));
    }
  }

  return (
    <div className="page-shell">
      <PageTopbar title={t("repos.topbar")} />

      <div className="workspace wide">
        <div className="grid-2">
          <section className="panel">
            <div className="panel-header">
              <div>
                <h2 className="panel-title">{t("repos.add")}</h2>
                <p className="section-subtitle" style={{ fontSize: 13 }}>
                  {t("repos.addSubtitle")}
                </p>
              </div>
            </div>
            <div className="panel-body">
              <div className="form-stack">
                <Field label={t("repos.name")}>
                  <input
                    aria-label="Name"
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder={t("repos.namePlaceholder")}
                  />
                </Field>
                <Field label={t("repos.sourceType")}>
                  <Select value={sourceType} onChange={(v) => setSourceType(v as "git" | "local")}>
                    <option value="git">{t("repos.sourceGit")}</option>
                    <option value="local">{t("repos.sourceLocal")}</option>
                  </Select>
                </Field>
                {sourceType === "git" ? (
                  <>
                    <Field label={t("repos.gitUrl")}>
                      <input
                        className="mono"
                        type="text"
                        value={gitUrl}
                        onChange={(e) => setGitUrl(e.target.value)}
                        placeholder="https://github.com/org/repo.git"
                      />
                    </Field>
                    <Field label={t("repos.branch")}>
                      <input
                        type="text"
                        value={branch}
                        onChange={(e) => setBranch(e.target.value)}
                        placeholder="main"
                      />
                    </Field>
                  </>
                ) : (
                  <Field
                    label={t("repos.projectPath")}
                    hint={t("repos.projectPathHint")}
                  >
                    <input
                      className="mono"
                      type="text"
                      value={localPath}
                      onChange={(e) => setLocalPath(e.target.value)}
                      placeholder={t("repos.projectPathPlaceholder")}
                    />
                  </Field>
                )}
                <Field label={t("repos.logSourceType")}>
                  <Select value={logType} onChange={(v) => setLogType(v as LogSourceCfg["type"])}>
                    <option value="none">{t("repos.logStdout")}</option>
                    <option value="local_dir">{t("repos.logFile")}</option>
                    <option value="http">{t("repos.logHttp")}</option>
                  </Select>
                </Field>

                {logType === "local_dir" && (
                  <Field label={t("repos.logPath")}>
                    <input
                      type="text"
                      value={logPath}
                      onChange={(e) => setLogPath(e.target.value)}
                      placeholder="/var/log/app"
                    />
                  </Field>
                )}
                {logType === "http" && (
                  <>
                    <Field label={t("repos.logUrl")}>
                      <input
                        type="text"
                        value={logUrl}
                        onChange={(e) => setLogUrl(e.target.value)}
                        placeholder="https://logs.example.com/stream"
                      />
                    </Field>
                    <Field label={t("repos.logHeaders")}>
                      <textarea value={logHeaders} onChange={(e) => setLogHeaders(e.target.value)} placeholder="{}" rows={3} />
                    </Field>
                  </>
                )}

                <div className="actions-row">
                  <Button variant="secondary" onClick={resetForm}>{t("common.cancel")}</Button>
                  <Button onClick={addRepo}>
                    <i className="ti ti-plus" aria-hidden="true" />
                    {t("repos.addBtn")}
                  </Button>
                  {err && <span style={{ color: "var(--err)" }}>{err}</span>}
                </div>
              </div>
            </div>
          </section>

          <aside className="panel" style={{ minHeight: 520 }}>
            <div className="panel-header">
              <h2 className="panel-title">{t("repos.configured")}</h2>
              <Badge tone="dim">{t("common.total", { count: repos.length })}</Badge>
            </div>
            <div className="panel-body list-stack">
              {repos.length === 0 ? (
                <p className="section-subtitle" style={{ margin: 0, fontSize: 13 }}>{t("repos.noRepos")}</p>
              ) : repos.map((repo) => (
                <ListCard
                  key={repo.id}
                  icon={repo.clone_status === "failed" ? "ti-folder-x" : (repo.source_type === "local" ? "ti-folder" : "ti-folder-code")}
                  name={repo.name || repo.git_url}
                  meta={repo.git_url}
                  side={(
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <StatusPill status={repo.clone_status} label={repo.clone_status === "ready" ? t("status.active") : undefined} />
                      {repo.clone_status === "failed" && (
                        <Button variant="secondary" onClick={() => retryClone(repo.id)}>{t("repos.retry")}</Button>
                      )}
                      <button
                        type="button"
                        className="button secondary"
                        style={{ padding: "0 10px", color: "var(--text-danger, #ff4d4f)" }}
                        onClick={() => deleteRepo(repo)}
                        aria-label={t("repos.deleteAria")}
                      >
                        <i className="ti ti-trash" aria-hidden="true" />
                      </button>
                    </div>
                  )}
                >
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginTop: 10, alignItems: "center" }}>
                    {repo.source_type === "local" ? (
                      <span className="mono list-meta"><i className="ti ti-folder" aria-hidden="true" /> {t("repos.local")}</span>
                    ) : (
                      <span className="mono list-meta"><i className="ti ti-git-branch" aria-hidden="true" /> {repo.branch || "main"}</span>
                    )}
                    <span className="mono list-meta"><i className="ti ti-terminal-2" aria-hidden="true" /> {logSourceLabel(repo.log_source, t)}</span>
                    <Badge tone={cloneTone(repo.clone_status)}>{repo.clone_status}</Badge>
                    {repo.commit_sha && <span className="mono list-meta">{repo.commit_sha.slice(0, 7)}</span>}
                    {repo.clone_status === "failed" && repo.clone_error && (
                      <span style={{ color: "var(--err)", fontSize: 12 }}>{repo.clone_error}</span>
                    )}
                  </div>
                </ListCard>
              ))}
            </div>
          </aside>
        </div>
      </div>
    </div>
  );
}
