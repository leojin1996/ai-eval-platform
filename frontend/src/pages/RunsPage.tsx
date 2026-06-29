import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import type { Repo, RunListItem } from "../types";
import { Button, Field, MetricCard, Modal, PageTopbar, PassRateBar, Select, StatusPill } from "../components/ui";
import { mergeAnalysisInstructions } from "../judgeDimensions";
import { useI18n } from "../i18n";
import type { TransKey } from "../i18n";

const PAGE_SIZE = 10;
const COLUMN_DEFS = [
  { key: "run", labelKey: "runs.colRun" },
  { key: "dataset", labelKey: "runs.colDataset" },
  { key: "judge", labelKey: "runs.colJudge" },
  { key: "status", labelKey: "runs.colStatus" },
  { key: "passRate", labelKey: "runs.colPassRate" },
  { key: "timestamp", labelKey: "runs.colTimestamp" },
  { key: "actions", labelKey: "runs.colActions" },
] as const satisfies ReadonlyArray<{ key: string; labelKey: TransKey }>;
type ColumnKey = typeof COLUMN_DEFS[number]["key"];
const DEFAULT_VISIBLE_COLUMNS: Record<ColumnKey, boolean> = {
  run: true,
  dataset: true,
  judge: true,
  status: true,
  passRate: true,
  timestamp: true,
  actions: true,
};

type Trend = { label: string; tone: "ok" | "err" };

function TrendChip({ trend }: { trend: Trend | null }) {
  if (!trend) return null;
  return (
    <span className={`badge tone-${trend.tone}`} style={{ position: "absolute", right: 30, top: 34 }}>
      <i className={`ti ${trend.tone === "ok" ? "ti-trending-up" : "ti-trending-down"}`} aria-hidden="true" />
      {trend.label}
    </span>
  );
}

function IconButton({
  icon,
  label,
  onClick,
  disabled = false,
}: {
  icon: string;
  label: string;
  onClick?: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      className="button secondary"
      aria-label={label}
      style={{ minWidth: 38, padding: 0 }}
      onClick={onClick}
      disabled={disabled}
    >
      <i className={`ti ${icon}`} aria-hidden="true" />
    </button>
  );
}

function statusLabelKey(status: string): TransKey {
  if (status === "running") return "runs.statusRunning";
  if (status === "pending") return "runs.statusPending";
  if (status === "failed") return "runs.statusFailed";
  if (status === "cancelled") return "status.cancelled";
  return "runs.statusCompleted";
}

function startOfDay(date: Date): Date {
  const copy = new Date(date);
  copy.setHours(0, 0, 0, 0);
  return copy;
}

function addDays(date: Date, days: number): Date {
  const copy = new Date(date);
  copy.setDate(copy.getDate() + days);
  return copy;
}

function runsBetween(runs: RunListItem[], start: Date, end: Date): RunListItem[] {
  return runs.filter((run) => {
    if (!run.started_at) return false;
    const started = new Date(run.started_at);
    return !Number.isNaN(started.getTime()) && started >= start && started < end;
  });
}

function averagePassRate(runs: RunListItem[]): number | null {
  const rates = runs.map((r) => r.pass_rate).filter((r): r is number => r != null);
  if (rates.length === 0) return null;
  return rates.reduce((a, b) => a + b, 0) / rates.length;
}

function formatPercentPoints(value: number): string {
  const rounded = Math.round(value * 10) / 10;
  const abs = Math.abs(rounded);
  const body = Number.isInteger(abs) ? String(abs) : abs.toFixed(1);
  return `${rounded >= 0 ? "+" : "-"}${body}%`;
}

function countTrend(current: number, previous: number): Trend | null {
  if (previous === 0) {
    if (current === 0) return null;
    return { label: "+100%", tone: "ok" };
  }
  const change = ((current - previous) / previous) * 100;
  return { label: formatPercentPoints(change), tone: change >= 0 ? "ok" : "err" };
}

function passRateTrend(current: number | null, previous: number | null): Trend | null {
  if (current == null) return null;
  const prev = previous == null ? 0 : previous;
  const change = (current - prev) * 100;
  return { label: formatPercentPoints(change), tone: change >= 0 ? "ok" : "err" };
}

function runLabel(run: RunListItem): string {
  return `RUN-${run.id}`;
}

function passRateText(rate: number | null | undefined): string {
  return rate == null ? "--" : `${Math.round(rate * 100)}%`;
}

function datasetLabel(run: RunListItem): string {
  if (run.eval_set_name) return run.eval_set_name;
  if (run.eval_set_id != null) return `Eval Set #${run.eval_set_id}`;
  return "—";
}

function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "—";
  const localIso = value.match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/);
  const hasTimezone = /(?:z|[+-]\d{2}:?\d{2})$/i.test(value);
  if (localIso && !hasTimezone) {
    return `${localIso[1]}-${localIso[2]}-${localIso[3]} ${localIso[4]}:${localIso[5]}`;
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function csvEscape(value: unknown): string {
  const text = String(value ?? "");
  return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

function runsToCsv(runs: RunListItem[]): string {
  const header = ["Run ID", "Dataset", "Judge", "Status", "Pass Rate", "Timestamp"];
  const rows = runs.map((run) => [
    runLabel(run),
    datasetLabel(run),
    run.judge_provider_model,
    run.status,
    passRateText(run.pass_rate),
    formatTimestamp(run.started_at),
  ]);
  return [header, ...rows].map((row) => row.map(csvEscape).join(",")).join("\n");
}

function downloadTextFile(filename: string, text: string) {
  const blob = new Blob([text], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function RunsPage() {
  const { t, lang } = useI18n();
  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [showFilters, setShowFilters] = useState(false);
  const [showColumns, setShowColumns] = useState(false);
  const [statusFilter, setStatusFilter] = useState("all");
  const [visibleColumns, setVisibleColumns] = useState<Record<ColumnKey, boolean>>(DEFAULT_VISIBLE_COLUMNS);
  const [page, setPage] = useState(0);
  const [openActionsFor, setOpenActionsFor] = useState<number | null>(null);
  const [actionMsg, setActionMsg] = useState("");
  const [actionOk, setActionOk] = useState(false);
  const [analyzeRunTarget, setAnalyzeRunTarget] = useState<RunListItem | null>(null);
  const [readyRepos, setReadyRepos] = useState<Repo[]>([]);
  const [models, setModels] = useState<string[]>([]);
  const [analyzeForm, setAnalyzeForm] = useState({
    repo_id: "",
    analysis_model: "",
    analysis_prompt: "",
    force: false,
  });
  const [analyzeSubmitting, setAnalyzeSubmitting] = useState(false);
  const [selectedForCompare, setSelectedForCompare] = useState<Set<number>>(new Set());
  const navigate = useNavigate();

  function toggleSelect(id: number) {
    setSelectedForCompare((prev) => {
      const next = new Set(prev);
      if (next.has(id)) { next.delete(id); } else if (next.size < 2) { next.add(id); }
      return next;
    });
  }

  useEffect(() => {
    api.listRuns().then(setRuns).catch(() => setRuns([]));
  }, []);

  useEffect(() => {
    setPage(0);
  }, [statusFilter, runs.length]);

  const totalRuns = runs.length;
  const avgPassRateValue = averagePassRate(runs);
  const avgPassRate = avgPassRateValue != null ? `${Math.round(avgPassRateValue * 100)}%` : "--";
  const activeRuns = runs.filter((r) => r.status === "running" || r.status === "pending").length;
  const todayStart = startOfDay(new Date());
  const todayRuns = runsBetween(runs, todayStart, addDays(todayStart, 1));
  const comparisonStart = addDays(todayStart, -1);
  const comparisonRuns = runsBetween(runs, comparisonStart, addDays(comparisonStart, 1));
  const totalRunsTrend = countTrend(todayRuns.length, comparisonRuns.length);
  
  const runsWithRate = runs.filter((r) => r.pass_rate != null);
  const latestPassRate = runsWithRate.length > 0 ? (runsWithRate[0].pass_rate ?? null) : null;
  const previousPassRate = runsWithRate.length > 1 ? (runsWithRate[1].pass_rate ?? null) : null;
  const avgPassRateTrend = passRateTrend(latestPassRate, previousPassRate);

  const filteredRuns = statusFilter === "all" ? runs : runs.filter((run) => run.status === statusFilter);
  const totalPages = Math.max(1, Math.ceil(filteredRuns.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages - 1);
  const pageRuns = filteredRuns.slice(safePage * PAGE_SIZE, safePage * PAGE_SIZE + PAGE_SIZE);
  const firstVisible = filteredRuns.length === 0 ? 0 : safePage * PAGE_SIZE + 1;
  const lastVisible = Math.min(filteredRuns.length, safePage * PAGE_SIZE + PAGE_SIZE);
  const visibleColumnCount = Math.max(1, COLUMN_DEFS.filter((column) => visibleColumns[column.key]).length);

  function toggleColumn(key: ColumnKey) {
    setVisibleColumns((current) => ({ ...current, [key]: !current[key] }));
  }

  async function openAnalyzeDialog(run: RunListItem) {
    setActionMsg("");
    setOpenActionsFor(null);
    setAnalyzeRunTarget(run);
    setAnalyzeForm({
      repo_id: run.repo_id ? String(run.repo_id) : "",
      analysis_model: "",
      analysis_prompt: "",
      force: false,
    });
    try {
      const [repos, catalog] = await Promise.all([
        api.listRepos(),
        api.listModels().catch(() => ({ models: [] as string[] })),
      ]);
      setReadyRepos(repos.filter((repo) => repo.clone_status === "ready"));
      setModels(catalog.models);
    } catch (e) {
      setActionMsg(String(e));
    }
  }

  async function startAnalysis() {
    if (!analyzeRunTarget) return;
    setActionMsg("");
    setAnalyzeSubmitting(true);
    try {
      await api.analyzeRun(analyzeRunTarget.id, {
        analysis_locale: lang,
        ...(analyzeForm.repo_id ? { repo_id: Number(analyzeForm.repo_id) } : {}),
        ...(analyzeForm.analysis_model ? { analysis_model: analyzeForm.analysis_model } : {}),
        analysis_prompt: mergeAnalysisInstructions(lang, analyzeForm.analysis_prompt),
        force: analyzeForm.force,
      });
      setActionOk(true);
      setActionMsg(t("runs.analysisQueued", { id: analyzeRunTarget.id }));
      setAnalyzeRunTarget(null);
    } catch (e) {
      setActionOk(false);
      setActionMsg(String(e));
    } finally {
      setAnalyzeSubmitting(false);
    }
  }

  async function cancelRun(run: RunListItem) {
    setActionMsg("");
    try {
      await api.cancelRun(run.id);
      const runs = await api.listRuns();
      setRuns(runs);
      setActionOk(true);
      setActionMsg(t("runs.cancelRequested", { id: run.id }));
      setOpenActionsFor(null);
    } catch (e) {
      setActionOk(false);
      setActionMsg(String(e));
    }
  }

  async function rerunRun(run: RunListItem) {
    setActionMsg("");
    try {
      const out = await api.rerunRun(run.id);
      setActionOk(true);
      setActionMsg(t("runs.rerunQueued", { id: out.run_id }));
      setOpenActionsFor(null);
      navigate(`/runs/${out.run_id}`);
    } catch (e) {
      setActionOk(false);
      setActionMsg(String(e));
    }
  }

  async function deleteRun(run: RunListItem) {
    if (run.status === "pending" || run.status === "running") {
      setActionOk(false);
      setActionMsg(t("runs.cancelBeforeDelete"));
      setOpenActionsFor(null);
      return;
    }
    if (!window.confirm(t("runs.confirmDelete", { label: runLabel(run) }))) return;
    setActionMsg("");
    try {
      await api.deleteRun(run.id);
      setRuns((current) => current.filter((item) => item.id !== run.id));
      setSelectedForCompare((prev) => {
        const next = new Set(prev);
        next.delete(run.id);
        return next;
      });
      setOpenActionsFor(null);
      setActionOk(true);
      setActionMsg(t("runs.deleted", { label: runLabel(run) }));
    } catch (e) {
      setActionOk(false);
      setActionMsg(String(e));
    }
  }

  return (
    <div className="page-shell">
      <PageTopbar title={t("runs.topbar")} />

      <div className="workspace wide">
        <div className="page-intro">
          <div>
            <h1>{t("runs.title")}</h1>
            <p>{t("runs.subtitle")}</p>
          </div>
          <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
            <Button variant="secondary" onClick={() => setShowFilters((value) => !value)}>
              <i className="ti ti-filter" aria-hidden="true" />
              {t("runs.filter")}
            </Button>
            {selectedForCompare.size === 1 && (
              <span style={{ fontSize: 13, color: "var(--text-muted)" }}>{t("runs.selectOneMore")}</span>
            )}
            {selectedForCompare.size === 2 && (
              <Button variant="secondary" onClick={() => {
                const [a, b] = [...selectedForCompare].sort((x, y) => x - y);
                navigate(`/compare?a=${a}&b=${b}`);
                setSelectedForCompare(new Set());
              }}>
                <i className="ti ti-git-diff" aria-hidden="true" />
                {t("runs.compare")}
              </Button>
            )}
            <Link to="/new-run" style={{ textDecoration: "none" }}>
              <Button>
                <i className="ti ti-player-play" aria-hidden="true" />
                {t("runs.runEval")}
              </Button>
            </Link>
          </div>
        </div>

        <div className="metric-grid">
          <div style={{ position: "relative" }}>
            <MetricCard label={t("runs.totalRuns")} value={totalRuns} icon="ti-history" />
            <TrendChip trend={totalRunsTrend} />
          </div>
          <div style={{ position: "relative" }}>
            <MetricCard label={t("runs.avgPassRate")} value={avgPassRate} icon="ti-circle-check" />
            <TrendChip trend={avgPassRateTrend} />
          </div>
          <MetricCard label={t("runs.activeRuns")} value={<>{activeRuns} <span style={{ color: "var(--text-muted)", fontSize: 12 }}>{t("runs.processing")}</span></>} icon="ti-refresh" />
        </div>

        <section className="panel table-panel">
          <div className="panel-header">
            <h2 className="panel-title" style={{ fontSize: 19 }}>{t("runs.runHistory")}</h2>
            <div style={{ display: "flex", gap: 10 }}>
              <IconButton icon="ti-columns-3" label={t("runs.columns")} onClick={() => setShowColumns((value) => !value)} />
              <IconButton icon="ti-download" label={t("runs.download")} onClick={() => downloadTextFile("eval-runs.csv", runsToCsv(filteredRuns))} />
            </div>
          </div>

          {showFilters && (
            <div className="panel-header" style={{ justifyContent: "flex-start", gap: 20, background: "rgba(255, 255, 255, 0.01)" }}>
              <div style={{ width: 160 }}>
                <Field label={t("runs.colStatus")}>
                  <Select value={statusFilter} onChange={setStatusFilter}>
                    <option value="all">{t("runs.statusAll")}</option>
                    <option value="pending">{t("runs.statusPending")}</option>
                    <option value="running">{t("runs.statusRunning")}</option>
                    <option value="done">{t("runs.statusCompleted")}</option>
                    <option value="failed">{t("runs.statusFailed")}</option>
                  </Select>
                </Field>
              </div>
              <span className="field-hint">
                {t("runs.showingOf", { shown: filteredRuns.length, total: runs.length })}
              </span>
            </div>
          )}


          {showColumns && (
            <div className="panel-header" style={{ justifyContent: "flex-start", flexWrap: "wrap" }}>
              {COLUMN_DEFS.map((column) => (
                <label key={column.key} style={{ display: "inline-flex", alignItems: "center", gap: 6, color: "var(--text-muted)", fontWeight: 800 }}>
                  <input
                    type="checkbox"
                    checked={visibleColumns[column.key]}
                    onChange={() => toggleColumn(column.key)}
                  />
                  {t(column.labelKey)}
                </label>
              ))}
            </div>
          )}

          {actionMsg && (
            <div className="panel-header" style={{ color: actionOk ? "var(--ok)" : "var(--err)", fontSize: 13 }}>
              {actionMsg}
            </div>
          )}

          <table className="table">
            <thead>
              <tr>
                <th style={{ width: 40 }} />
                {COLUMN_DEFS.map((column) => visibleColumns[column.key] ? <th key={column.key}>{t(column.labelKey)}</th> : null)}
              </tr>
            </thead>
            <tbody>
              {pageRuns.length === 0 ? (
                <tr>
                  <td colSpan={visibleColumnCount + 1} style={{ textAlign: "center", color: "var(--text-dim)" }}>
                    {runs.length === 0 ? t("runs.emptyNoRuns") : t("runs.emptyNoMatch")}
                  </td>
                </tr>
              ) : pageRuns.map((run, rowIndex) => (
                <tr key={run.id}>
                  <td style={{ textAlign: "center" }}>
                    <input
                      type="checkbox"
                      checked={selectedForCompare.has(run.id)}
                      disabled={!selectedForCompare.has(run.id) && selectedForCompare.size >= 2}
                      onChange={() => toggleSelect(run.id)}
                      style={{ cursor: "pointer", accentColor: "var(--accent)" }}
                    />
                  </td>
                  {visibleColumns.run && (
                    <td>
                      <Link className="mono" to={`/runs/${run.id}`} style={{ color: "var(--accent-2)", textDecoration: "none" }}>
                        {runLabel(run)}
                      </Link>
                    </td>
                  )}
                  {visibleColumns.dataset && (
                    <td className="mono"><i className="ti ti-file-text" aria-hidden="true" /> {run.eval_set_name ? run.eval_set_name : (run.eval_set_id != null ? t("runs.datasetFallback", { id: run.eval_set_id }) : "—")}</td>
                  )}
                  {visibleColumns.judge && (
                    <td className="mono" style={{ color: "var(--text)" }}>{run.judge_provider_model}</td>
                  )}
                  {visibleColumns.status && (
                    <td><StatusPill status={run.status} label={t(statusLabelKey(run.status))} /></td>
                  )}
                  {visibleColumns.passRate && (
                    <td><PassRateBar rate={run.pass_rate} /></td>
                  )}
                  {visibleColumns.timestamp && (
                    <td className="mono" style={{ color: "var(--text-muted)" }}>{formatTimestamp(run.started_at)}</td>
                  )}
                  {visibleColumns.actions && (
                    <td style={{ position: "relative" }}>
                      <IconButton
                        icon="ti-dots"
                        label={t("runs.rowActions", { label: runLabel(run) })}
                        onClick={() => setOpenActionsFor((current) => current === run.id ? null : run.id)}
                      />
                      {openActionsFor === run.id && (
                        <div
                          role="menu"
                          style={{
                            position: "absolute",
                            right: 20,
                            zIndex: 20,
                            display: "flex",
                            flexDirection: "column",
                            gap: 4,
                            minWidth: 120,
                            padding: 6,
                            borderRadius: 8,
                            border: "1px solid var(--border)",
                            background: "var(--surface-2)",
                            boxShadow: "0 4px 12px rgba(0,0,0,0.2)",
                            ...(rowIndex === pageRuns.length - 1
                              ? { bottom: 8, top: "auto" }
                              : { top: 48 }),
                          }}
                        >
                          <Link className="button secondary" to={`/runs/${run.id}`} style={{ textDecoration: "none", minHeight: 28, padding: "0 10px", fontSize: 12, fontWeight: 500, borderRadius: 6 }}>
                            {t("runs.viewDetails")}
                          </Link>
                          <button
                            type="button"
                            className="button secondary"
                            onClick={() => openAnalyzeDialog(run)}
                            disabled={run.status !== "done" && run.status !== "failed" && run.status !== "cancelled"}
                            style={{ minHeight: 28, padding: "0 10px", fontSize: 12, fontWeight: 500, borderRadius: 6 }}
                          >
                            {t("runs.analyzeRun")}
                          </button>
                          {(run.status === "pending" || run.status === "running") && (
                            <button
                              type="button"
                              className="button secondary"
                              onClick={() => cancelRun(run)}
                              style={{ minHeight: 28, padding: "0 10px", fontSize: 12, fontWeight: 500, borderRadius: 6 }}
                            >
                              {t("runs.cancelRun")}
                            </button>
                          )}
                          {(run.status === "done" || run.status === "failed" || run.status === "cancelled") && (
                            <button
                              type="button"
                              className="button secondary"
                              onClick={() => rerunRun(run)}
                              style={{ minHeight: 28, padding: "0 10px", fontSize: 12, fontWeight: 500, borderRadius: 6 }}
                            >
                              {t("runs.rerun")}
                            </button>
                          )}
                          <button
                            type="button"
                            className="button secondary"
                            onClick={() => deleteRun(run)}
                            disabled={run.status === "pending" || run.status === "running"}
                            style={{ minHeight: 28, padding: "0 10px", fontSize: 12, fontWeight: 500, borderRadius: 6, color: "var(--text-danger, #ff4d4f)" }}
                          >
                            {t("common.delete")}
                          </button>
                        </div>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>

          <div className="panel-header" style={{ paddingTop: 18, paddingBottom: 18 }}>
            <span style={{ color: "var(--text-muted)", fontSize: 12 }}>
              {t("runs.showingEntries", { first: firstVisible, last: lastVisible, total: filteredRuns.length })}
            </span>
            <div style={{ display: "flex", gap: 8 }}>
              <IconButton
                icon="ti-chevron-left"
                label={t("runs.prevPage")}
                disabled={safePage === 0}
                onClick={() => setPage((current) => Math.max(0, current - 1))}
              />
              <IconButton
                icon="ti-chevron-right"
                label={t("runs.nextPage")}
                disabled={safePage >= totalPages - 1}
                onClick={() => setPage((current) => Math.min(totalPages - 1, current + 1))}
              />
            </div>
          </div>
        </section>

        {analyzeRunTarget && (
          <Modal title={t("analyze.title")} onClose={() => setAnalyzeRunTarget(null)} width={760}>
            <div className="form-stack" style={{ padding: 24 }}>
              <p style={{ margin: 0, color: "var(--text-muted)", fontSize: 13 }}>
                {t("analyze.configureFor", { label: runLabel(analyzeRunTarget) })}
              </p>

              <Field label={t("analyze.model")} hint={t("analyze.modelHint")}>
                <Select
                  value={analyzeForm.analysis_model}
                  onChange={(value) => setAnalyzeForm((prev) => ({ ...prev, analysis_model: value }))}
                  placeholder={t("analyze.serverDefault")}
                >
                  {models.map((model) => (
                    <option key={model} value={model}>{model}</option>
                  ))}
                </Select>
              </Field>

              <Field label={t("analyze.prompt")} hint={t("analyze.promptHint")}>
                <textarea
                  value={analyzeForm.analysis_prompt}
                  onChange={(event) => setAnalyzeForm((prev) => ({ ...prev, analysis_prompt: event.target.value }))}
                  placeholder={t("analyze.promptPlaceholder")}
                  rows={4}
                />
              </Field>

              <Field label={t("analyze.repo")} hint={t("analyze.repoHint")}>
                <Select
                  value={analyzeForm.repo_id}
                  onChange={(value) => setAnalyzeForm((prev) => ({ ...prev, repo_id: value }))}
                  placeholder={t("analyze.repoPlaceholder")}
                >
                  {readyRepos.map((repo) => (
                    <option key={repo.id} value={String(repo.id)}>
                      {repo.branch ? `${repo.name ?? repo.git_url}@${repo.branch}` : repo.name ?? repo.git_url}
                    </option>
                  ))}
                </Select>
              </Field>

              <label style={{ display: "flex", alignItems: "center", gap: 10, color: "var(--text)" }}>
                <input
                  type="checkbox"
                  checked={analyzeForm.force}
                  onChange={(event) => setAnalyzeForm((prev) => ({ ...prev, force: event.target.checked }))}
                />
                {t("analyze.force")}
              </label>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
                <Button variant="secondary" onClick={() => setAnalyzeRunTarget(null)}>
                  {t("common.cancel")}
                </Button>
                <Button onClick={startAnalysis} disabled={analyzeSubmitting}>
                  {analyzeSubmitting ? t("analyze.starting") : t("analyze.start")}
                </Button>
              </div>
            </div>
          </Modal>
        )}
      </div>
    </div>
  );
}
