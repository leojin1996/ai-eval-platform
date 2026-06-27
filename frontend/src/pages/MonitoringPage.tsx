import { useEffect, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api";
import type { MonitoringResponse } from "../types";
import { Field, MetricCard, PageTopbar, Select } from "../components/ui";
import { useI18n } from "../i18n";
import type { TransKey } from "../i18n";

const GROUP_OPTIONS: { value: string; labelKey: TransKey }[] = [
  { value: "target", labelKey: "mon.groupTarget" },
  { value: "eval_set", labelKey: "mon.groupDataset" },
  { value: "judge_model", labelKey: "mon.groupJudge" },
  { value: "status", labelKey: "mon.groupStatus" },
];

function formatPercent(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "--";
  return `${Math.round(value * 100)}%`;
}

function formatNumber(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "--";
  return Number.isInteger(value) ? String(value) : value.toFixed(2);
}

function formatInteger(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "--";
  return String(Math.round(value));
}

function formatMs(value: number | null | undefined): string {
  return value == null ? "--" : `${value} ms`;
}

function shortDate(value: string): string {
  const [, month, day] = value.match(/^(\d{4})-(\d{2})-(\d{2})$/) ?? [];
  return month && day ? `${month}/${day}` : value;
}

export function MonitoringPage() {
  const { t } = useI18n();
  const [rangeDays, setRangeDays] = useState("7");
  const [groupBy, setGroupBy] = useState("target");
  const [data, setData] = useState<MonitoringResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    setError("");
    api.getMonitoring(Number(rangeDays), groupBy)
      .then((payload) => {
        if (alive) setData(payload);
      })
      .catch((e) => {
        if (alive) {
          setData(null);
          setError(String(e));
        }
      });
    return () => {
      alive = false;
    };
  }, [rangeDays, groupBy]);

  const summary = data?.summary;
  const chartData = (data?.series ?? []).map((point) => ({
    ...point,
    label: shortDate(point.bucket),
    pass_rate_pct: point.avg_pass_rate == null ? null : Math.round(point.avg_pass_rate * 100),
    error_rate_pct: Math.round(point.error_rate * 100),
  }));
  const hasData = chartData.length > 0;

  return (
    <div className="page-shell">
      <PageTopbar title={t("mon.topbar")} />

      <div className="workspace wide">
        <div className="page-intro">
          <div>
            <h1>{t("mon.title")}</h1>
            <p>{t("mon.subtitle")}</p>
          </div>
          <div style={{ display: "flex", gap: 12, alignItems: "flex-end" }}>
            <Field label={t("mon.timeRange")}>
              <Select value={rangeDays} onChange={setRangeDays}>
                <option value="1">{t("mon.last24h")}</option>
                <option value="7">{t("mon.last7d")}</option>
                <option value="30">{t("mon.last30d")}</option>
              </Select>
            </Field>
            <Field label={t("mon.groupBy")}>
              <Select value={groupBy} onChange={setGroupBy}>
                {GROUP_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>{t(option.labelKey)}</option>
                ))}
              </Select>
            </Field>
          </div>
        </div>

        {error && (
          <section className="panel">
            <div className="panel-body" style={{ color: "var(--err)" }}>{error}</div>
          </section>
        )}

        <div className="metric-grid">
          <MetricCard label={t("mon.runs")} value={summary?.run_count ?? "--"} icon="ti-history" />
          <MetricCard label={t("mon.cases")} value={summary?.case_count ?? "--"} icon="ti-list-check" />
          <MetricCard label={t("mon.errorRate")} value={formatPercent(summary?.error_rate)} icon="ti-alert-triangle" />
          <MetricCard label={t("mon.p95Latency")} value={formatMs(summary?.latency_p95_ms)} icon="ti-gauge" />
          <MetricCard label={t("mon.passRate")} value={formatPercent(summary?.avg_pass_rate)} icon="ti-circle-check" />
          <MetricCard label={t("mon.avgScore")} value={formatNumber(summary?.avg_score)} icon="ti-chart-bar" />
          <MetricCard label={t("mon.llmCalls")} value={formatInteger(summary?.llm_call_count)} icon="ti-brain" />
          <MetricCard label={t("mon.inputTokens")} value={formatInteger(summary?.input_tokens_total)} icon="ti-login-2" />
          <MetricCard label={t("mon.outputTokens")} value={formatInteger(summary?.output_tokens_total)} icon="ti-logout-2" />
          <MetricCard label={t("mon.targetTokens")} value={summary?.target_tokens_total ?? "--"} icon="ti-coins" />
          <MetricCard label={t("mon.toolsCalled")} value={formatInteger(summary?.tools_called_total)} icon="ti-tool" />
        </div>

        <section className="panel">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">{t("mon.traceTrends")}</h2>
              <p className="section-subtitle" style={{ fontSize: 13 }}>
                {t("mon.traceTrendsSub")}
              </p>
            </div>
          </div>
          <div className="panel-body" style={{ height: 320 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 8, right: 20, bottom: 8, left: 0 }}>
                <CartesianGrid stroke="rgba(255,255,255,0.08)" vertical={false} />
                <XAxis dataKey="label" stroke="var(--text-muted)" tickLine={false} axisLine={false} />
                <YAxis stroke="var(--text-muted)" tickLine={false} axisLine={false} />
                <Tooltip
                  contentStyle={{ background: "var(--surface-2)", border: "1px solid var(--border)", color: "var(--text)" }}
                />
                <Line type="monotone" dataKey="run_count" name={t("mon.seriesRuns")} stroke="var(--accent)" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="error_rate_pct" name={t("mon.seriesErrorRate")} stroke="var(--err)" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="pass_rate_pct" name={t("mon.seriesPassRate")} stroke="var(--ok)" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>

        <div className="grid-2">
          <section className="panel">
            <div className="panel-header">
              <div>
                <h2 className="panel-title">{t("mon.llmOverTime")}</h2>
                <p className="section-subtitle" style={{ fontSize: 13 }}>
                  {t("mon.llmOverTimeSub")}
                </p>
              </div>
            </div>
            <div className="panel-body" style={{ height: 260 }}>
              {hasData ? (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 8, right: 20, bottom: 8, left: 0 }}>
                    <CartesianGrid stroke="rgba(255,255,255,0.08)" vertical={false} />
                    <XAxis dataKey="label" stroke="var(--text-muted)" tickLine={false} axisLine={false} />
                    <YAxis stroke="var(--text-muted)" tickLine={false} axisLine={false} />
                    <Tooltip
                      contentStyle={{ background: "var(--surface-2)", border: "1px solid var(--border)", color: "var(--text)" }}
                    />
                    <Line type="monotone" dataKey="llm_call_count" name={t("mon.seriesLlmCalls")} stroke="var(--accent)" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <p className="section-subtitle" style={{ textAlign: "center", marginTop: 90 }}>
                  {t("mon.noData")}
                </p>
              )}
            </div>
          </section>

          <section className="panel">
            <div className="panel-header">
              <div>
                <h2 className="panel-title">{t("mon.costTokens")}</h2>
                <p className="section-subtitle" style={{ fontSize: 13 }}>
                  {t("mon.costTokensSub")}
                </p>
              </div>
            </div>
            <div className="panel-body" style={{ height: 260 }}>
              {hasData ? (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 8, right: 20, bottom: 8, left: 0 }}>
                    <CartesianGrid stroke="rgba(255,255,255,0.08)" vertical={false} />
                    <XAxis dataKey="label" stroke="var(--text-muted)" tickLine={false} axisLine={false} />
                    <YAxis stroke="var(--text-muted)" tickLine={false} axisLine={false} />
                    <Tooltip
                      contentStyle={{ background: "var(--surface-2)", border: "1px solid var(--border)", color: "var(--text)" }}
                    />
                    <Line type="monotone" dataKey="input_tokens_total" name={t("mon.seriesInputTokens")} stroke="var(--run)" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="output_tokens_total" name={t("mon.seriesOutputTokens")} stroke="var(--accent)" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="target_tokens_total" name={t("mon.seriesTotalTokens")} stroke="var(--ok)" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <p className="section-subtitle" style={{ textAlign: "center", marginTop: 90 }}>
                  {t("mon.noData")}
                </p>
              )}
            </div>
          </section>
        </div>

        <section className="panel">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">{t("mon.tools")}</h2>
              <p className="section-subtitle" style={{ fontSize: 13 }}>
                {t("mon.toolsSub")}
              </p>
            </div>
          </div>
          <div className="panel-body" style={{ height: 260 }}>
            {hasData ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 8, right: 20, bottom: 8, left: 0 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.08)" vertical={false} />
                  <XAxis dataKey="label" stroke="var(--text-muted)" tickLine={false} axisLine={false} />
                  <YAxis stroke="var(--text-muted)" tickLine={false} axisLine={false} />
                  <Tooltip
                    contentStyle={{ background: "var(--surface-2)", border: "1px solid var(--border)", color: "var(--text)" }}
                  />
                  <Line type="monotone" dataKey="tools_called_total" name={t("mon.seriesToolsCalled")} stroke="var(--pending)" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <p className="section-subtitle" style={{ textAlign: "center", marginTop: 90 }}>
                {t("mon.noData")}
              </p>
            )}
          </div>
        </section>

        <section className="panel table-panel">
          <div className="panel-header">
            <h2 className="panel-title">{t("mon.groups")}</h2>
            <span className="badge tone-dim">{t("mon.groupsCount", { count: data?.groups.length ?? 0 })}</span>
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>{t("mon.colName")}</th>
                <th>{t("mon.runs")}</th>
                <th>{t("mon.cases")}</th>
                <th>{t("mon.errorRate")}</th>
                <th>{t("mon.passRate")}</th>
                <th>{t("mon.p95Latency")}</th>
                <th>{t("mon.llmCalls")}</th>
                <th>{t("mon.targetTokens")}</th>
                <th>{t("mon.toolsCalled")}</th>
              </tr>
            </thead>
            <tbody>
              {(data?.groups ?? []).length === 0 ? (
                <tr>
                  <td colSpan={9} style={{ textAlign: "center", color: "var(--text-dim)" }}>
                    {t("mon.noGroupData")}
                  </td>
                </tr>
              ) : data?.groups.map((group) => (
                <tr key={group.key}>
                  <td className="mono">{group.label}</td>
                  <td>{group.run_count}</td>
                  <td>{group.case_count}</td>
                  <td>{formatPercent(group.error_rate)}</td>
                  <td>{formatPercent(group.avg_pass_rate)}</td>
                  <td>{formatMs(group.latency_p95_ms)}</td>
                  <td>{group.llm_call_count}</td>
                  <td>{group.target_tokens_total}</td>
                  <td>{group.tools_called_total}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </div>
  );
}
