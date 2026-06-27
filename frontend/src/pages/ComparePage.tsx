import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import type { CompareResult, CompareCaseDiff } from "../types";
import { useI18n } from "../i18n";
import type { TransKey } from "../i18n";

type TFn = (key: TransKey, params?: Record<string, string | number>) => string;

const STATUS_CONFIG: Record<
  CompareCaseDiff["status"],
  { labelKey: TransKey; color: string }
> = {
  improved: { labelKey: "compare.improved", color: "var(--ok)" },
  regressed: { labelKey: "compare.regressed", color: "var(--err)" },
  stable_pass: { labelKey: "compare.pass", color: "var(--text-muted)" },
  stable_fail: { labelKey: "compare.fail", color: "var(--run)" },
  only_a: { labelKey: "compare.onlyA", color: "var(--run)" },
  only_b: { labelKey: "compare.onlyB", color: "var(--cyan)" },
  both_error: { labelKey: "compare.error_", color: "var(--err)" },
};

function fmt(v: number | null) {
  return v != null ? `${(v * 100).toFixed(1)}%` : "—";
}

function RunCard({ label, info, t }: { label: string; info: CompareResult["run_a"]; t: TFn }) {
  return (
    <div
      style={{
        background: "var(--surface)",
        border: "1px solid var(--border)",
        borderRadius: 12,
        padding: "16px 18px",
        flex: 1,
      }}
    >
      <div
        style={{
          fontSize: 11,
          color: "var(--text-muted)",
          textTransform: "uppercase",
          letterSpacing: ".5px",
          marginBottom: 6,
        }}
      >
        {label}
      </div>
      <div style={{ fontWeight: 600, marginBottom: 2 }}>
        {info.target_name || t("run.title", { id: info.id })}
      </div>
      <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 10 }}>
        {info.eval_set_name || "—"}{" "}
        <Link
          to={`/runs/${info.id}`}
          style={{ color: "var(--accent-2)", fontSize: 11 }}
        >
          RUN-{info.id}
        </Link>
      </div>
      <div style={{ fontSize: 26, fontWeight: 700 }}>{fmt(info.pass_rate)}</div>
      <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>
        {t("compare.passed", { passed: info.passed ?? "?", total: info.total ?? "?" })}
      </div>
    </div>
  );
}

function Chip({
  label,
  value,
  color,
}: {
  label: string;
  value: number;
  color: string;
}) {
  return (
    <div
      style={{
        background: "var(--surface)",
        border: "1px solid var(--border)",
        borderRadius: 10,
        padding: "10px 18px",
        textAlign: "center",
        minWidth: 110,
      }}
    >
      <div style={{ fontSize: 26, fontWeight: 700, color, lineHeight: 1.1 }}>
        {value}
      </div>
      <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 3 }}>
        {label}
      </div>
    </div>
  );
}

export function ComparePage() {
  const { t } = useI18n();
  const [params] = useSearchParams();
  const runA = Number(params.get("a"));
  const runB = Number(params.get("b"));
  const [result, setResult] = useState<CompareResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    if (!runA || !runB) return;
    setResult(null);
    setError(null);
    api
      .compareRuns(runA, runB)
      .then(setResult)
      .catch((e) => setError(String(e)));
  }, [runA, runB]);

  if (!runA || !runB) {
    return (
      <div style={{ padding: "32px", color: "var(--text-muted)" }}>
        {t("compare.missingIds")} <code>?a=1&amp;b=2</code>
      </div>
    );
  }

  if (error) {
    return <div style={{ padding: "32px", color: "var(--err)" }}>{t("compare.error", { error })}</div>;
  }

  if (!result) {
    return (
      <div style={{ padding: "32px", color: "var(--text-muted)" }}>{t("compare.loading")}</div>
    );
  }

  const delta = result.delta_pass_rate;
  const deltaColor =
    delta > 0 ? "var(--ok)" : delta < 0 ? "var(--err)" : "var(--text-muted)";

  const visibleCases = showAll
    ? result.cases
    : result.cases.filter(
        (c) => c.status === "improved" || c.status === "regressed"
      );

  return (
    <div className="page-shell">
      <div
        className="workspace wide"
        style={{ paddingTop: 24 }}
      >
        <div style={{ marginBottom: 22 }}>
          <h1 style={{ fontSize: 20, margin: "0 0 4px", fontWeight: 700 }}>
            {t("compare.title")}
          </h1>
          <p style={{ margin: 0, color: "var(--text-muted)", fontSize: 13 }}>
            <Link to={`/runs/${runA}`} style={{ color: "var(--accent-2)" }}>
              RUN-{runA}
            </Link>{" "}
            {t("compare.vs")}{" "}
            <Link to={`/runs/${runB}`} style={{ color: "var(--accent-2)" }}>
              RUN-{runB}
            </Link>
          </p>
        </div>

        {/* Run cards + delta */}
        <div
          style={{
            display: "flex",
            gap: 16,
            alignItems: "stretch",
            marginBottom: 20,
          }}
        >
          <RunCard label={t("compare.runABaseline")} info={result.run_a} t={t} />
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              padding: "0 8px",
            }}
          >
            <div
              style={{ fontSize: 30, fontWeight: 700, color: deltaColor }}
            >
              {delta > 0 ? "+" : ""}
              {(delta * 100).toFixed(1)}%
            </div>
            <div
              style={{
                fontSize: 11,
                color: "var(--text-muted)",
                textTransform: "uppercase",
                letterSpacing: ".4px",
              }}
            >
              {t("compare.deltaPassRate")}
            </div>
          </div>
          <RunCard label={t("compare.runBNew")} info={result.run_b} t={t} />
        </div>

        {/* KPI chips */}
        <div
          style={{
            display: "flex",
            gap: 12,
            flexWrap: "wrap",
            marginBottom: 24,
          }}
        >
          <Chip label={t("compare.improved")} value={result.improved} color="var(--ok)" />
          <Chip label={t("compare.regressed")} value={result.regressed} color="var(--err)" />
          <Chip label={t("compare.stablePass")} value={result.stable_pass} color="var(--text-muted)" />
          <Chip label={t("compare.stableFail")} value={result.stable_fail} color="var(--run)" />
        </div>

        {/* Cases table */}
        <div className="panel table-panel">
          <div className="panel-header">
            <h2 className="panel-title">
              {showAll
                ? t("compare.allCases", { count: result.cases.length })
                : (visibleCases.length !== 1
                    ? t("compare.changedCasesPlural", { count: visibleCases.length })
                    : t("compare.changedCases", { count: visibleCases.length }))}
            </h2>
            <button
              type="button"
              className="button secondary"
              style={{ fontSize: 12 }}
              onClick={() => setShowAll((v) => !v)}
            >
              {showAll ? t("compare.changedOnly") : t("compare.showAll")}
            </button>
          </div>

          <table className="table">
            <thead>
              <tr>
                <th>{t("compare.colId")}</th>
                <th>{t("compare.colStatus")}</th>
                <th>{t("compare.colScoreA")}</th>
                <th>{t("compare.colScoreB")}</th>
                <th>{t("compare.colDeltaScore")}</th>
              </tr>
            </thead>
            <tbody>
              {visibleCases.length === 0 ? (
                <tr>
                  <td
                    colSpan={5}
                    style={{
                      textAlign: "center",
                      color: "var(--text-dim)",
                      padding: "24px 0",
                    }}
                  >
                    {t("compare.noChanged")}
                  </td>
                </tr>
              ) : (
                visibleCases.map((c) => {
                  const mapped = STATUS_CONFIG[c.status];
                  const cfg = mapped
                    ? { label: t(mapped.labelKey), color: mapped.color }
                    : { label: c.status, color: "var(--text-muted)" };
                  return (
                    <tr key={c.external_id}>
                      <td className="mono" style={{ fontSize: 12 }}>
                        {c.external_id}
                      </td>
                      <td>
                        <span style={{ color: cfg.color, fontWeight: 600 }}>
                          {cfg.label}
                        </span>
                      </td>
                      <td className="mono">
                        {c.score_a?.toFixed(1) ?? "—"}
                      </td>
                      <td className="mono">
                        {c.score_b?.toFixed(1) ?? "—"}
                      </td>
                      <td
                        className="mono"
                        style={{
                          color:
                            c.score_delta != null
                              ? c.score_delta > 0
                                ? "var(--ok)"
                                : c.score_delta < 0
                                ? "var(--err)"
                                : "var(--text-muted)"
                              : "var(--text-muted)",
                        }}
                      >
                        {c.score_delta != null
                          ? `${c.score_delta > 0 ? "+" : ""}${c.score_delta.toFixed(2)}`
                          : "—"}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
