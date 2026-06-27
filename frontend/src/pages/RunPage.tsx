import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import {
  BarChart,
  Bar,
  Cell,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { api } from "../api";
import type { Repo, RunStatus, RunCaseRow } from "../types";
import { MetricCard, StatusPill, Card, Button, Badge, Modal, Field, Select } from "../components/ui";
import { useI18n } from "../i18n";

const EVAL_TERMINAL = new Set(["done", "failed", "cancelled"]);
const ANALYSIS_ACTIVE = new Set(["pending", "running"]);

function barColor(score: number): string {
  if (score < 2.5) return "var(--err)";
  if (score < 4) return "var(--run)";
  return "var(--ok)";
}

function splitGoldenAnswer(text: string): { body: string; meta: string[] } {
  const lines = text.split("\n");
  const meta: string[] = [];
  let bodyEnd = lines.length;

  for (let i = lines.length - 1; i >= 0; i -= 1) {
    const line = lines[i].trim();
    if (!line) continue;
    if (/^(Answer source:|Original FAQ question:)/.test(line)) {
      meta.unshift(lines[i].trim());
      bodyEnd = i;
    } else {
      break;
    }
  }

  while (bodyEnd > 0 && !lines[bodyEnd - 1].trim()) {
    bodyEnd -= 1;
  }

  return { body: lines.slice(0, bodyEnd).join("\n").trim(), meta };
}

function CaseSection({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <p
        style={{
          margin: "0 0 4px",
          fontSize: 11,
          textTransform: "uppercase",
          letterSpacing: "0.07em",
          color: "var(--text-muted)",
        }}
      >
        {label}
      </p>
      {children}
    </div>
  );
}

// Defensive renderer for loosely-typed fix objects from AnalysisSummary.fixes
function FixItem({ fix }: { fix: Record<string, unknown> }) {
  const priority = typeof fix.priority === "string" ? fix.priority : null;
  const file = typeof fix.file === "string" ? fix.file : null;
  const ref = typeof fix.ref === "string" ? fix.ref : null;
  const line =
    typeof fix.line === "number"
      ? fix.line
      : typeof fix.line === "string"
      ? fix.line
      : null;
  const title = typeof fix.title === "string" ? fix.title : null;
  const detail = typeof fix.detail === "string" ? fix.detail : null;
  const suggestion = typeof fix.suggestion === "string" ? fix.suggestion : null;
  const location = file ?? ref;

  return (
    <div
      style={{
        display: "flex",
        alignItems: "flex-start",
        gap: 8,
        padding: "6px 0",
        borderBottom: "1px solid var(--border)",
      }}
    >
      {priority && <Badge tone="run">{priority}</Badge>}
      {location != null && (
        <Badge tone="pending">
          {location}
          {line != null ? `:${line}` : ""}
        </Badge>
      )}
      <span style={{ fontSize: 13, color: "var(--text)" }}>
        {title ?? detail ?? suggestion ?? JSON.stringify(fix)}
      </span>
      {title && (detail || suggestion) && (
        <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
          {detail ?? suggestion}
        </span>
      )}
    </div>
  );
}

export function RunPage() {
  const { t } = useI18n();
  const { id } = useParams();
  const navigate = useNavigate();
  const runId = Number(id);
  const [run, setRun] = useState<RunStatus | null>(null);
  const [cases, setCases] = useState<RunCaseRow[]>([]);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [analyzeOpen, setAnalyzeOpen] = useState(false);
  const [readyRepos, setReadyRepos] = useState<Repo[]>([]);
  const [models, setModels] = useState<string[]>([]);
  const [analyzeForm, setAnalyzeForm] = useState({
    repo_id: "",
    analysis_model: "",
    analysis_prompt: "",
    force: false,
  });
  const [analyzeError, setAnalyzeError] = useState("");
  const [analyzeSubmitting, setAnalyzeSubmitting] = useState(false);
  const [actionSubmitting, setActionSubmitting] = useState(false);
  const [actionError, setActionError] = useState("");
  const [reportError, setReportError] = useState("");
  // Nonce incremented by Re-analyze to restart the polling effect
  const [analyzeNonce, setAnalyzeNonce] = useState(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    let alive = true;

    async function tick() {
      const r = await api.getRun(runId);
      if (!alive) return;
      setRun(r);

      const evalDone = EVAL_TERMINAL.has(r.status);
      const analysisActive = ANALYSIS_ACTIVE.has(r.analysis_status ?? "");

      if (evalDone) {
        // Fetch cases when eval becomes terminal
        const fetchedCases = await api.getRunCases(runId);
        if (!alive) return;
        setCases(fetchedCases);

        // Keep polling while analysis is still in progress
        if (analysisActive) {
          timer.current = setTimeout(tick, 2000);
        }
      } else {
        // Eval still running — refresh progress and any completed cases
        const fetchedCases = await api.getRunCases(runId);
        if (!alive) return;
        setCases(fetchedCases);
        timer.current = setTimeout(tick, 2000);
      }
    }

    tick().catch(() => {});
    return () => {
      alive = false;
      if (timer.current) clearTimeout(timer.current);
    };
  }, [runId, analyzeNonce]);

  // Second effect: after analysis becomes terminal, re-fetch cases for diagnosis
  // This is handled by the tick() loop — when analysis was active and then becomes
  // terminal on a subsequent tick, we re-fetch cases at that point.
  // We use a separate state flag to know if we should re-fetch.
  const prevAnalysisActiveRef = useRef(false);
  useEffect(() => {
    if (!run) return;
    const wasActive = prevAnalysisActiveRef.current;
    const isActive = ANALYSIS_ACTIVE.has(run.analysis_status ?? "");
    prevAnalysisActiveRef.current = isActive;

    if (wasActive && !isActive && EVAL_TERMINAL.has(run.status)) {
      // Analysis just went terminal — re-fetch cases to pick up diagnosis
      api.getRunCases(runId).then(setCases).catch(() => {});
    }
  }, [run, runId]);

  async function openReport(format: "html" | "md" | "json") {
    if (!run) return;
    setReportError("");
    const popup = window.open("", "_blank");
    if (!popup) {
      setReportError(t("run.reportPopupBlocked"));
      return;
    }
    popup.opener = null;
    try {
      const blob = await api.getReportBlob(run.id, format);
      const url = URL.createObjectURL(blob);
      popup.location.href = url;
      setTimeout(() => URL.revokeObjectURL(url), 30_000);
    } catch (e) {
      popup.close();
      setReportError(e instanceof Error ? e.message : t("run.reportFailed"));
    }
  }

  async function openAnalyzeDialog() {
    if (!run) return;
    setAnalyzeOpen(true);
    setAnalyzeError("");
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
      setAnalyzeError(String(e));
    }
  }

  async function handleStartAnalysis() {
    if (!run) return;
    setAnalyzeSubmitting(true);
    setAnalyzeError("");
    try {
      await api.analyzeRun(runId, {
        ...(analyzeForm.repo_id ? { repo_id: Number(analyzeForm.repo_id) } : {}),
        ...(analyzeForm.analysis_model ? { analysis_model: analyzeForm.analysis_model } : {}),
        ...(analyzeForm.analysis_prompt.trim()
          ? { analysis_prompt: analyzeForm.analysis_prompt.trim() }
          : {}),
        force: analyzeForm.force,
      });
      setAnalyzeOpen(false);
      setRun((prev) =>
        prev ? { ...prev, analysis_status: "pending", analysis_summary: {} } : prev
      );
      setAnalyzeNonce((n) => n + 1);
    } catch (e) {
      setAnalyzeError(String(e));
    } finally {
      setAnalyzeSubmitting(false);
    }
  }

  async function handleCancelRun() {
    if (!run || run.cancel_requested) return;
    setActionSubmitting(true);
    setActionError("");
    try {
      await api.cancelRun(runId);
      setRun((prev) => (prev ? { ...prev, cancel_requested: true } : prev));
      const r = await api.getRun(runId);
      setRun(r);
    } catch (e) {
      setActionError(String(e));
    } finally {
      setActionSubmitting(false);
    }
  }

  async function handleRerun() {
    if (!run) return;
    setActionSubmitting(true);
    setActionError("");
    try {
      const out = await api.rerunRun(runId);
      navigate(`/runs/${out.run_id}`);
    } catch (e) {
      setActionError(String(e));
    } finally {
      setActionSubmitting(false);
    }
  }

  function toggleExpand(externalId: string) {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(externalId)) {
        next.delete(externalId);
      } else {
        next.add(externalId);
      }
      return next;
    });
  }

  if (!run) return <p>{t("run.loading", { id: runId })}</p>;

  const s = run.summary || {};
  const dimData = Object.entries(s.dimension_avg || {}).map(
    ([dimension, avg]) => ({ dimension, avg })
  );

  const passRatePct =
    s.pass_rate != null && !isNaN(s.pass_rate) && (s.judged ?? 0) > 0
      ? `${Math.round(s.pass_rate * 100)}%`
      : "—";
  const passedOf =
    s.passed != null && s.judged != null && s.judged > 0 ? `${s.passed}/${s.judged}` : "—";
  const errorsVal = s.errors != null && (s.completed ?? s.judged ?? 0) > 0 ? String(s.errors) : "—";
  const latencyVal =
    s.latency_p95_ms != null ? `${s.latency_p95_ms} ms` : "—";

  const evalRunning = !EVAL_TERMINAL.has(run.status);
  const progressTotal = s.total ?? 0;
  const progressCompleted = s.completed ?? cases.length;
  const progressPct = s.progress_pct ?? (progressTotal ? Math.round(progressCompleted / progressTotal * 100) : 0);

  const analysisStatus = run.analysis_status;
  const showAnalysis =
    analysisStatus != null && analysisStatus !== "none" && analysisStatus !== "";
  const analysisSummary = run.analysis_summary;
  const canCancel = (run.status === "pending" || run.status === "running") && !run.cancel_requested;
  const cancelPending = Boolean(run.cancel_requested) && run.status === "running";
  const canRerun = run.status === "done" || run.status === "failed" || run.status === "cancelled";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      {/* Header */}
      <div>
        <Link
          to="/"
          style={{
            fontSize: 13,
            color: "var(--text-muted)",
            textDecoration: "none",
            display: "inline-flex",
            alignItems: "center",
            gap: 4,
            marginBottom: 8,
          }}
        >
          <i className="ti ti-arrow-left" aria-hidden="true" />
          {t("run.backToRuns")}
        </Link>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <h1
              style={{
                margin: 0,
                fontSize: 24,
                fontWeight: 500,
                color: "var(--text)",
              }}
            >
              {t("run.title", { id: run.id })}
            </h1>
            <StatusPill status={run.status} label={cancelPending ? t("run.cancelling") : undefined} />
            {showAnalysis && analysisStatus && (
              <StatusPill status={analysisStatus} />
            )}
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            {canCancel && (
              <Button variant="secondary" onClick={handleCancelRun} disabled={actionSubmitting}>
                {actionSubmitting ? t("run.cancelling") : t("run.cancelRun")}
              </Button>
            )}
            {canRerun && (
              <Button onClick={handleRerun} disabled={actionSubmitting}>
                {actionSubmitting ? t("run.starting") : t("run.rerun")}
              </Button>
            )}
          </div>
        </div>

        {actionError && (
          <p style={{ margin: "8px 0 0", fontSize: 13, color: "var(--err)" }}>{actionError}</p>
        )}

        {cancelPending && (
          <p style={{ margin: "8px 0 0", fontSize: 13, color: "var(--text-muted)" }}>
            {t("run.cancelRequested")}
          </p>
        )}

        {(run.status === "failed" || run.status === "cancelled") && s.error && (
          <p style={{ margin: "8px 0 0", fontSize: 13, color: "var(--err)" }}>{s.error}</p>
        )}

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 12,
            margin: "8px 0 0",
            fontSize: 13,
            color: "var(--text-muted)",
          }}
        >
          <span>
            {t("run.judge")}{" "}
            <span style={{ fontFamily: "monospace", color: "var(--text)" }}>
              {run.judge_provider && run.judge_model
                ? `${run.judge_provider}/${run.judge_model}`
                : run.judge_model ?? "—"}
            </span>
            {run.judge_prompt_version && (
              <>
                {" "}· {t("run.prompt")}{" "}
                <span style={{ fontFamily: "monospace", color: "var(--text)" }}>
                  {run.judge_prompt_version}
                </span>
              </>
            )}
          </span>
          {run.target_name && (
            <span>
              {t("run.target")} <span style={{ fontFamily: "monospace", color: "var(--text)" }}>{run.target_name}</span>
            </span>
          )}
          {run.eval_set_name && (
            <span>
              {t("run.dataset")} <span style={{ fontFamily: "monospace", color: "var(--text)" }}>{run.eval_set_name}</span>
            </span>
          )}
          {run.repo_name && (
            <span>
              {t("run.repo")}{" "}
              <span style={{ fontFamily: "monospace", color: "var(--text)" }}>
                {run.repo_branch ? `${run.repo_name}@${run.repo_branch}` : run.repo_name}
              </span>
            </span>
          )}
        </div>
      </div>

      {/* Metric cards */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(4, 1fr)",
          gap: 16,
        }}
      >
        <MetricCard label={t("run.passRate")} value={passRatePct} icon="ti-chart-bar" />
        <MetricCard label={t("run.passed")} value={passedOf} icon="ti-check" />
        <MetricCard label={t("run.errors")} value={errorsVal} icon="ti-alert-circle" />
        <MetricCard label={t("run.latencyP95")} value={latencyVal} icon="ti-clock" />
      </div>

      {/* Single-turn note */}
      <Card
        style={{
          background:
            "color-mix(in srgb, var(--pending) 8%, var(--surface))",
          borderColor: "color-mix(in srgb, var(--pending) 30%, var(--border))",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Badge tone="pending">{t("run.note")}</Badge>
          <span style={{ fontSize: 13, color: "var(--text)" }}>
            {t("run.singleTurnPrefix")}<strong>{t("run.singleTurnNote")}</strong>{t("run.singleTurnSuffix")}
          </span>
        </div>
      </Card>

      {/* Evaluation progress (while running) */}
      {evalRunning && progressTotal > 0 && (
        <Card>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
            <p
              style={{
                margin: 0,
                fontSize: 12,
                textTransform: "uppercase",
                letterSpacing: "0.07em",
                color: "var(--text-muted)",
                fontWeight: 500,
              }}
            >
              {t("run.evalProgress")}
            </p>
            <span style={{ fontSize: 13, color: "var(--text-muted)" }}>
              {t("run.autoRefreshing")}
            </span>
          </div>
          <div
            style={{
              width: "100%",
              height: 10,
              borderRadius: 999,
              background: "var(--border)",
              overflow: "hidden",
              marginBottom: 10,
            }}
          >
            <div
              style={{
                height: "100%",
                width: `${Math.min(progressPct, 100)}%`,
                background: "var(--run)",
                borderRadius: 999,
                transition: "width 0.4s ease",
              }}
            />
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 16, fontSize: 14, color: "var(--text)" }}>
            <span>
              <strong>{progressCompleted}</strong>
              <span style={{ color: "var(--text-muted)" }}>{t("run.casesCompleted", { total: progressTotal })}</span>
            </span>
            <span style={{ fontFamily: "monospace", color: "var(--run)" }}>{progressPct}%</span>
            {s.last_completed_id && (
              <span style={{ color: "var(--text-muted)" }}>
                {t("run.latest")} <span style={{ fontFamily: "monospace", color: "var(--text)" }}>#{s.last_completed_id}</span>
              </span>
            )}
          </div>
        </Card>
      )}

      {/* Dimension chart */}
      {dimData.length > 0 && (
        <Card>
          <p
            style={{
              margin: "0 0 12px",
              fontSize: 12,
              textTransform: "uppercase",
              letterSpacing: "0.07em",
              color: "var(--text-muted)",
              fontWeight: 500,
            }}
          >
            {t("run.dimensionScores")}
          </p>
          <div style={{ width: "100%", height: 220 }}>
            <ResponsiveContainer>
              <BarChart data={dimData}>
                <XAxis
                  dataKey="dimension"
                  tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                />
                <YAxis
                  domain={[0, 5]}
                  tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                />
                <Tooltip
                  contentStyle={{
                    background: "var(--surface)",
                    border: "1px solid var(--border)",
                    color: "var(--text)",
                  }}
                />
                <Bar dataKey="avg">
                  {dimData.map((entry) => (
                    <Cell
                      key={entry.dimension}
                      fill={barColor(entry.avg as number)}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      {/* Root-cause summary panel (white-box) */}
      {showAnalysis && (
        <Card>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              marginBottom: 12,
            }}
          >
            <p
              style={{
                margin: 0,
                fontSize: 12,
                textTransform: "uppercase",
                letterSpacing: "0.07em",
                color: "var(--text-muted)",
                fontWeight: 500,
              }}
            >
              {t("run.rootCauseSummary")}
            </p>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              {analysisStatus && <StatusPill status={analysisStatus} />}
              <Button variant="secondary" onClick={openAnalyzeDialog}>
                {t("run.analyzeRun")}
              </Button>
            </div>
          </div>

          {analysisSummary?.error && (
            <p style={{ margin: "0 0 12px", fontSize: 14, color: "var(--err)" }}>
              {analysisSummary.error}
            </p>
          )}

          {analysisSummary?.summary && (
            <p style={{ margin: "0 0 12px", fontSize: 14, color: "var(--text)" }}>
              {analysisSummary.summary}
            </p>
          )}

          {analysisSummary?.fixes && analysisSummary.fixes.length > 0 && (
            <div>
              <p
                style={{
                  margin: "0 0 8px",
                  fontSize: 12,
                  color: "var(--text-muted)",
                }}
              >
                {t("run.suggestedFixes", { count: analysisSummary.fixes.length })}
              </p>
              {analysisSummary.fixes.map((fix, i) => (
                <FixItem key={i} fix={fix} />
              ))}
            </div>
          )}

          {analysisSummary?.analyzed != null && (
            <p
              style={{
                margin: "12px 0 0",
                fontSize: 12,
                color: "var(--text-dim)",
              }}
            >
              {t("run.casesAnalyzed", { count: analysisSummary.analyzed })}
            </p>
          )}
        </Card>
      )}

      {analyzeOpen && (
        <Modal title={t("analyze.title")} onClose={() => setAnalyzeOpen(false)} width={760}>
          <div className="form-stack" style={{ padding: 24 }}>
            {analysisSummary?.error && (
              <div
                style={{
                  padding: "10px 12px",
                  borderRadius: 8,
                  border: "1px solid color-mix(in srgb, var(--err) 35%, var(--border))",
                  color: "var(--err)",
                  background: "color-mix(in srgb, var(--err) 8%, var(--surface))",
                  fontSize: 13,
                }}
              >
                {analysisSummary.error}
              </div>
            )}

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
                onChange={(e) => setAnalyzeForm((prev) => ({ ...prev, analysis_prompt: e.target.value }))}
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
                onChange={(e) => setAnalyzeForm((prev) => ({ ...prev, force: e.target.checked }))}
              />
              {t("analyze.force")}
            </label>

            {analyzeError && (
              <p style={{ margin: 0, color: "var(--err)", fontSize: 13 }}>{analyzeError}</p>
            )}

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
              <Button variant="secondary" onClick={() => setAnalyzeOpen(false)}>
                {t("common.cancel")}
              </Button>
              <Button onClick={handleStartAnalysis} disabled={analyzeSubmitting}>
                {analyzeSubmitting ? t("analyze.starting") : t("analyze.start")}
              </Button>
            </div>
          </div>
        </Modal>
      )}

      {/* Per-case list — show completed cases live while eval is running */}
      {cases.length > 0 && (
        <Card>
          <p
            style={{
              margin: "0 0 12px",
              fontSize: 12,
              textTransform: "uppercase",
              letterSpacing: "0.07em",
              color: "var(--text-muted)",
              fontWeight: 500,
            }}
          >
            {evalRunning
              ? (progressTotal
                  ? t("run.completedCasesTotal", { count: cases.length, total: progressTotal })
                  : t("run.completedCases", { count: cases.length }))
              : t("run.casesCount", { count: cases.length })}
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            {cases.map((c) => {
              const isExpanded = expanded.has(c.external_id);
              const state = c.error ? "error" : c.passed ? "pass" : "fail";
              const stateColor =
                state === "pass"
                  ? "var(--ok)"
                  : state === "error"
                  ? "var(--pending)"
                  : "var(--err)";
              const hasDiagnosis = !!c.diagnosis;

              return (
                <div
                  key={c.external_id}
                  style={{
                    border: "1px solid var(--border)",
                    borderRadius: 8,
                    overflow: "hidden",
                  }}
                >
                  {/* Row header */}
                  <button
                    onClick={() => toggleExpand(c.external_id)}
                    aria-label={t("run.caseAria", { id: c.external_id })}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 12,
                      width: "100%",
                      padding: "10px 14px",
                      background: "transparent",
                      border: "none",
                      cursor: "pointer",
                      textAlign: "left",
                      color: "var(--text)",
                    }}
                  >
                    <span
                      style={{
                        fontFamily: "monospace",
                        fontSize: 13,
                        color: "var(--text-muted)",
                        minWidth: 40,
                      }}
                    >
                      #{c.external_id}
                    </span>
                    <span
                      style={{
                        fontFamily: "monospace",
                        fontSize: 12,
                        color: stateColor,
                        fontWeight: 600,
                        minWidth: 50,
                      }}
                    >
                      {state.toUpperCase()}
                    </span>
                    <span
                      style={{
                        fontFamily: "monospace",
                        fontSize: 13,
                        color: "var(--text-muted)",
                        minWidth: 40,
                      }}
                    >
                      {c.overall_score ?? "—"}
                    </span>
                    <span
                      style={{
                        fontFamily: "monospace",
                        fontSize: 12,
                        color: "var(--text-dim)",
                      }}
                    >
                      {c.latency_ms != null ? `${c.latency_ms} ms` : "—"}
                    </span>
                    {hasDiagnosis && (
                      <Badge tone="err">{t("run.diagnosisBadge")}</Badge>
                    )}
                    <span style={{ marginLeft: "auto", color: "var(--text-dim)", fontSize: 12 }}>
                      <i
                        className={`ti ${isExpanded ? "ti-chevron-up" : "ti-chevron-down"}`}
                        aria-hidden="true"
                      />
                    </span>
                  </button>

                  {/* Expanded diagnosis block */}
                  {isExpanded && (
                    <div
                      style={{
                        padding: "12px 14px",
                        borderTop: "1px solid var(--border)",
                        background: "color-mix(in srgb, var(--border) 50%, var(--surface))",
                        display: "flex",
                        flexDirection: "column",
                        gap: 14,
                      }}
                    >
                      {/* Question */}
                      {c.question && (
                        <CaseSection label={t("run.sectionQuestion")}>
                          <p style={{ margin: 0, fontSize: 13, color: "var(--text)", whiteSpace: "pre-wrap" }}>
                            {c.question}
                          </p>
                        </CaseSection>
                      )}

                      {/* Golden answer */}
                      {c.golden_answer && (() => {
                        const { body, meta } = splitGoldenAnswer(c.golden_answer);
                        return (
                          <CaseSection label={t("run.sectionGolden")}>
                            <p className="case-answer-text">{body || c.golden_answer}</p>
                            {meta.length > 0 && meta.map((line) => (
                              <p key={line} className="case-answer-meta">{line}</p>
                            ))}
                          </CaseSection>
                        );
                      })()}

                      {/* Target model answer */}
                      {c.answer && (
                        <CaseSection label={t("run.sectionTargetAnswer")}>
                          <p className="case-answer-text">{c.answer}</p>
                        </CaseSection>
                      )}

                      {c.error && (
                        <CaseSection label={t("run.sectionError")}>
                          <p style={{ margin: 0, fontSize: 13, color: "var(--err)", whiteSpace: "pre-wrap" }}>
                            {c.error}
                          </p>
                        </CaseSection>
                      )}

                      {/* Judge feedback: overall rationale + per-dimension scores */}
                      {(c.judge_rationale || c.scores?.length > 0) && (
                        <CaseSection label={t("run.sectionJudgeFeedback")}>
                          {c.judge_rationale && (
                            <p style={{ margin: "0 0 8px", fontSize: 13, color: "var(--text)", whiteSpace: "pre-wrap" }}>
                              {c.judge_rationale}
                            </p>
                          )}
                          {c.scores?.length > 0 && (
                            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                              {c.scores.map((dim) => (
                                <div key={dim.dimension} style={{ display: "flex", gap: 10, alignItems: "baseline" }}>
                                  <span
                                    style={{
                                      minWidth: 110,
                                      fontSize: 12,
                                      fontFamily: "monospace",
                                      color: "var(--text-muted)",
                                    }}
                                  >
                                    {dim.dimension}
                                  </span>
                                  <span
                                    style={{
                                      minWidth: 28,
                                      fontSize: 12,
                                      fontWeight: 600,
                                      fontFamily: "monospace",
                                      color: barColor(dim.score),
                                    }}
                                  >
                                    {dim.score}
                                  </span>
                                  {dim.rationale && (
                                    <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
                                      {dim.rationale}
                                    </span>
                                  )}
                                </div>
                              ))}
                            </div>
                          )}
                        </CaseSection>
                      )}

                      {c.passed && !hasDiagnosis && (
                        <span
                          style={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: 4,
                            color: "var(--ok)",
                            fontSize: 13,
                          }}
                        >
                          <i className="ti ti-check" aria-hidden="true" />
                          {t("run.passedNoDiagnosis")}
                        </span>
                      )}

                      {hasDiagnosis && c.diagnosis && (c.diagnosis as { error?: string }).error && (
                        <span
                          style={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: 6,
                            color: "var(--err)",
                            fontSize: 13,
                          }}
                        >
                          <i className="ti ti-alert-triangle" aria-hidden="true" />
                          {t("run.diagnosisFailed", { error: (c.diagnosis as { error?: string }).error ?? "" })}
                        </span>
                      )}

                      {hasDiagnosis && c.diagnosis && !(c.diagnosis as { error?: string }).error && (
                        <div
                          style={{
                            display: "flex",
                            flexDirection: "column",
                            gap: 10,
                          }}
                        >
                          {/* Root cause */}
                          <div>
                            <p
                              style={{
                                margin: "0 0 4px",
                                fontSize: 11,
                                textTransform: "uppercase",
                                letterSpacing: "0.07em",
                                color: "var(--text-muted)",
                              }}
                            >
                              {t("run.rootCause")}
                            </p>
                            <p
                              style={{
                                margin: 0,
                                fontSize: 13,
                                color: "var(--text)",
                              }}
                            >
                              {c.diagnosis.root_cause}
                            </p>
                          </div>

                          {/* Evidence chips */}
                          {(c.diagnosis.evidence?.length ?? 0) > 0 && (
                            <div>
                              <p
                                style={{
                                  margin: "0 0 6px",
                                  fontSize: 11,
                                  textTransform: "uppercase",
                                  letterSpacing: "0.07em",
                                  color: "var(--text-muted)",
                                }}
                              >
                                {t("run.evidence")}
                              </p>
                              <div
                                style={{ display: "flex", flexWrap: "wrap", gap: 6 }}
                              >
                                {c.diagnosis.evidence?.map((ev, i) => (
                                  <span
                                    key={i}
                                    title={ev.note}
                                    style={{
                                      display: "inline-flex",
                                      alignItems: "center",
                                      gap: 4,
                                      padding: "2px 8px",
                                      borderRadius: 4,
                                      fontSize: 12,
                                      fontFamily: "monospace",
                                      background:
                                        "color-mix(in srgb, var(--accent) 12%, var(--surface))",
                                      color: "var(--text)",
                                      border: "1px solid var(--border)",
                                    }}
                                  >
                                    <Badge tone={ev.kind === "code" ? "pending" : "run"}>
                                      {ev.kind}
                                    </Badge>
                                    {ev.ref}
                                    {ev.note && (
                                      <span
                                        style={{
                                          color: "var(--text-muted)",
                                          fontSize: 11,
                                        }}
                                      >
                                        {ev.note}
                                      </span>
                                    )}
                                  </span>
                                ))}
                              </div>
                            </div>
                          )}

                          {/* Suggested fix */}
                          {c.diagnosis.suggested_fix && (
                            <div>
                              <p
                                style={{
                                  margin: "0 0 4px",
                                  fontSize: 11,
                                  textTransform: "uppercase",
                                  letterSpacing: "0.07em",
                                  color: "var(--text-muted)",
                                }}
                              >
                                {t("run.suggestedFix")}
                              </p>
                              <p
                                style={{
                                  margin: 0,
                                  fontSize: 13,
                                  color: "var(--text)",
                                }}
                              >
                                {c.diagnosis.suggested_fix}
                              </p>
                            </div>
                          )}

                          {/* Confidence */}
                          {c.diagnosis.confidence != null && (
                            <div>
                              <p
                                style={{
                                  margin: "0 0 4px",
                                  fontSize: 11,
                                  textTransform: "uppercase",
                                  letterSpacing: "0.07em",
                                  color: "var(--text-muted)",
                                }}
                              >
                                {t("run.confidence")}
                              </p>
                              <div
                                style={{
                                  display: "flex",
                                  alignItems: "center",
                                  gap: 8,
                                }}
                              >
                                <div
                                  style={{
                                    flex: 1,
                                    maxWidth: 160,
                                    height: 6,
                                    borderRadius: 3,
                                    background: "var(--border)",
                                    overflow: "hidden",
                                  }}
                                >
                                  <div
                                    style={{
                                      height: "100%",
                                      width: `${Math.round(
                                        c.diagnosis.confidence * 100
                                      )}%`,
                                      background: "var(--accent)",
                                      borderRadius: 3,
                                    }}
                                  />
                                </div>
                                <span
                                  style={{
                                    fontFamily: "monospace",
                                    fontSize: 12,
                                    color: "var(--text-muted)",
                                  }}
                                >
                                  {Math.round(c.diagnosis.confidence * 100)}%
                                </span>
                              </div>
                            </div>
                          )}
                        </div>
                      )}

                      {!c.passed && !hasDiagnosis && (
                        <span
                          style={{
                            fontSize: 13,
                            color: "var(--text-dim)",
                            fontStyle: "italic",
                          }}
                        >
                          {t("run.noDiagnosis")}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </Card>
      )}

      {/* Report download links */}
      {EVAL_TERMINAL.has(run.status) && (
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span
            style={{ fontSize: 13, color: "var(--text-muted)" }}
          >
            {t("run.downloadReport")}
          </span>
          {(["html", "md", "json"] as const).map((fmt) => (
            <button
              key={fmt}
              type="button"
              onClick={() => openReport(fmt)}
              style={{
                display: "inline-flex",
                alignItems: "center",
                padding: "6px 12px",
                borderRadius: 6,
                border: "1px solid var(--border)",
                fontSize: 13,
                color: "var(--text)",
                fontFamily: "monospace",
                background: "var(--panel)",
                cursor: "pointer",
              }}
            >
              {fmt.toUpperCase()}
            </button>
          ))}
          {reportError && <span style={{ color: "var(--err)", fontSize: 13 }}>{reportError}</span>}
        </div>
      )}

    </div>
  );
}
