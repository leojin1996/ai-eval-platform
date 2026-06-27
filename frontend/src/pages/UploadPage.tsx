import { useEffect, useState } from "react";
import { api } from "../api";
import type { EvalSet, ManualEvalEntry, CaseRow } from "../types";
import { Badge, Button, Dropzone, Field, ListCard, PageTopbar, Modal } from "../components/ui";
import { useI18n } from "../i18n";
import type { TransKey } from "../i18n";

type TFn = (key: TransKey, params?: Record<string, string | number>) => string;

function formatDatasetMeta(set: EvalSet, t: TFn): string {
  const date = set.created_at ? t("upload.updatedAt", { time: relativeTime(set.created_at, t) }) : t("upload.updatedUnknown");
  const extension = set.name.includes(".") ? set.name.split(".").pop()?.toUpperCase() : "CSV";
  if (set.description) return `${set.description} · ${date} · ${extension}`;
  return `${date} · ${extension}`;
}

function formatRowCount(count: number, t: TFn): string {
  return count >= 1000 ? t("upload.rowsK", { count: (count / 1000).toFixed(1) }) : t("upload.rows", { count });
}

function relativeTime(value: string, t: TFn): string {
  const created = new Date(value).getTime();
  if (Number.isNaN(created)) return t("time.recently");
  const diffMs = Math.max(0, Date.now() - created);
  const minutes = Math.floor(diffMs / 60000);
  if (minutes < 1) return t("time.justNow");
  if (minutes < 60) return t("time.minutesAgo", { n: minutes });
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return t("time.hoursAgo", { n: hours });
  const days = Math.floor(hours / 24);
  if (days < 30) return t("time.daysAgo", { n: days });
  const months = Math.floor(days / 30);
  if (months < 12) return t("time.monthsAgo", { n: months });
  return t("time.yearsAgo", { n: Math.floor(months / 12) });
}

function fileTypeIcon(name: string): string {
  if (name.toLowerCase().endsWith(".xlsx")) return "ti-file-spreadsheet";
  if (name.toLowerCase().endsWith(".csv")) return "ti-file-text";
  return "ti-braces";
}

export function UploadPage() {
  const { t } = useI18n();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [manualName, setManualName] = useState("");
  const [manualRows, setManualRows] = useState<ManualEvalEntry[]>([
    { input_prompt: "", expected_output: "" },
    { input_prompt: "", expected_output: "" },
  ]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [sets, setSets] = useState<EvalSet[]>([]);
  const [activeTab, setActiveTab] = useState<"upload" | "manual">("upload");
  const [showAllDatasets, setShowAllDatasets] = useState(false);
  const [viewingSet, setViewingSet] = useState<EvalSet | null>(null);
  const [viewCases, setViewCases] = useState<CaseRow[]>([]);
  const [viewCasesLoading, setViewCasesLoading] = useState(false);
  const [viewPage, setViewPage] = useState(0);
  const CASES_PER_PAGE = 10;

  const refresh = () => api.listEvalSets().then(setSets).catch(() => {});

  useEffect(() => {
    refresh();
  }, []);

  async function submit() {
    const datasetName = name.trim();
    if (!datasetName) {
      setErr(t("upload.enterName"));
      setMsg("");
      return;
    }
    if (!file) {
      setErr(t("upload.pickFile"));
      setMsg("");
      return;
    }
    setErr("");
    setMsg(t("upload.uploading"));
    try {
      const res = await api.uploadEvalSet(datasetName, file, description);
      setMsg(t("upload.imported", { count: res.case_count, id: res.id }));
      setName("");
      setDescription("");
      setFile(null);
      setShowAllDatasets(true);
      refresh();
    } catch (e) {
      setErr(String(e));
      setMsg("");
    }
  }

  function switchTab(tab: "upload" | "manual") {
    setActiveTab(tab);
    setErr("");
    setMsg("");
  }

  function updateManualRow(index: number, field: keyof ManualEvalEntry, value: string) {
    setManualRows((rows) => rows.map((row, i) => (
      i === index ? { ...row, [field]: value } : row
    )));
  }

  function removeManualRow(index: number) {
    setManualRows((rows) => rows.filter((_, i) => i !== index));
  }

  function addManualRow() {
    setManualRows((rows) => [...rows, { input_prompt: "", expected_output: "" }]);
  }

  async function openDataset(set: EvalSet) {
    setViewingSet(set);
    setViewCasesLoading(true);
    setViewPage(0);
    try {
      const cases = await api.listCases(set.id);
      setViewCases(cases);
    } catch (e) {
      console.error(e);
    } finally {
      setViewCasesLoading(false);
    }
  }

  async function deleteDataset(set: EvalSet) {
    if (!window.confirm(t("upload.confirmDelete", { name: set.name }))) return;
    try {
      await api.deleteEvalSet(set.id);
      refresh();
    } catch (e: any) {
      alert(t("upload.failedDelete", { error: e.message || String(e) }));
    }
  }

  async function submitManual() {
    const datasetName = manualName.trim();
    const entries = manualRows
      .map((row) => ({
        input_prompt: row.input_prompt.trim(),
        expected_output: row.expected_output.trim(),
      }))
      .filter((row) => row.input_prompt || row.expected_output);

    if (!datasetName) {
      setErr(t("upload.enterName"));
      return;
    }
    if (entries.length === 0) {
      setErr(t("upload.addOnePrompt"));
      return;
    }
    if (entries.some((row) => !row.input_prompt)) {
      setErr(t("upload.eachRowNeeds"));
      return;
    }

    setErr("");
    setMsg(t("upload.saving"));
    try {
      const res = await api.createManualEvalSet(datasetName, entries);
      setMsg(t("upload.savedManual", { count: res.case_count, id: res.id }));
      setShowAllDatasets(true);
      setManualName("");
      setManualRows([
        { input_prompt: "", expected_output: "" },
        { input_prompt: "", expected_output: "" },
      ]);
      refresh();
    } catch (e) {
      setErr(String(e));
      setMsg("");
    }
  }

  return (
    <div className="page-shell">
      <PageTopbar title={t("upload.topbar")} />

      <div className="workspace wide">
        <div className="grid-2">
          <section className="panel">
            <div className="panel-header">
              <h2 className="panel-title">{t("upload.addNew")}</h2>
              <div className="badge tone-dim" style={{ padding: 6, borderRadius: 10 }}>
                <button
                  type="button"
                  className={`button ${activeTab === "upload" ? "secondary" : ""}`}
                  style={{ minHeight: 36 }}
                  onClick={() => switchTab("upload")}
                  role="tab"
                  aria-selected={activeTab === "upload"}
                >
                  {t("upload.tabUpload")}
                </button>
                <button
                  type="button"
                  className={`button ${activeTab === "manual" ? "secondary" : ""}`}
                  style={{ minHeight: 36, color: activeTab === "manual" ? undefined : "var(--text-muted)" }}
                  onClick={() => switchTab("manual")}
                  role="tab"
                  aria-selected={activeTab === "manual"}
                >
                  {t("upload.tabManual")}
                </button>
              </div>
            </div>

            <div className="panel-body">
              {activeTab === "upload" ? (
                <div className="form-stack">
                  <div className="form-grid">
                    <Field label={t("upload.datasetName")}>
                      <input
                        type="text"
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder={t("upload.namePlaceholderUpload")}
                      />
                    </Field>
                    <Field label={t("upload.descriptionOptional")}>
                      <input
                        type="text"
                        value={description}
                        onChange={(e) => setDescription(e.target.value)}
                        placeholder={t("upload.descriptionPlaceholder")}
                      />
                    </Field>
                  </div>

                  <Dropzone onFile={setFile} />
                  {file && <span className="field-hint">{t("upload.selected", { name: file.name })}</span>}

                  <div className="actions-row">
                    {msg && <span style={{ color: "var(--ok)" }}>{msg}</span>}
                    {err && <span style={{ color: "var(--err)" }}>{err}</span>}
                    <Button onClick={submit}>
                      <i className="ti ti-upload" aria-hidden="true" />
                      {t("upload.uploadDataset")}
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="form-stack">
                  <Field label={t("upload.datasetName")}>
                    <input
                      type="text"
                      value={manualName}
                      onChange={(e) => setManualName(e.target.value)}
                      placeholder={t("upload.namePlaceholderManual")}
                    />
                  </Field>

                  <div className="manual-entry-header">
                    <h3>{t("upload.dataEntries")}</h3>
                    <button type="button" className="link-button" onClick={addManualRow}>
                      <i className="ti ti-plus" aria-hidden="true" />
                      {t("upload.addRow")}
                    </button>
                  </div>

                  <div className="manual-entry-list">
                    {manualRows.map((row, index) => (
                      <div className="manual-entry-row" key={index} style={{ gridTemplateColumns: manualRows.length > 1 ? "1fr 1fr auto" : "1fr 1fr" }}>
                        <Field label={t("upload.inputPrompt")}>
                          <textarea
                            rows={3}
                            value={row.input_prompt}
                            onChange={(e) => updateManualRow(index, "input_prompt", e.target.value)}
                            placeholder={t("upload.inputPlaceholder")}
                          />
                        </Field>
                        <Field label={t("upload.expectedOutput")}>
                          <textarea
                            rows={3}
                            value={row.expected_output}
                            onChange={(e) => updateManualRow(index, "expected_output", e.target.value)}
                            placeholder={t("upload.expectedPlaceholder")}
                          />
                        </Field>
                        {manualRows.length > 1 && (
                          <button
                            type="button"
                            className="button secondary"
                            style={{ padding: "0 14px", height: "100%", background: "rgba(244, 161, 155, 0.15)", borderColor: "rgba(244, 161, 155, 0.26)", color: "var(--err)" }}
                            onClick={() => removeManualRow(index)}
                            aria-label={t("upload.deleteRow")}
                          >
                            <i className="ti ti-trash" aria-hidden="true" style={{ fontSize: 20 }} />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>

                  <div className="actions-row">
                    {msg && <span style={{ color: "var(--ok)" }}>{msg}</span>}
                    {err && <span style={{ color: "var(--err)" }}>{err}</span>}
                    <Button onClick={submitManual}>
                      {t("upload.saveDataset")}
                    </Button>
                  </div>
                </div>
              )}
            </div>
          </section>

          <aside className="panel" style={{ minHeight: 520, display: "flex", flexDirection: "column" }}>
            <div className="panel-header">
              <h2 className="panel-title">{t("upload.existing")}</h2>
              <Badge tone="dim">{t("common.total", { count: sets.length })}</Badge>
            </div>
            <div className="panel-body list-stack" style={{ flex: 1 }}>
              {sets.length === 0 ? (
                <p className="section-subtitle" style={{ margin: 0, fontSize: 13 }}>{t("upload.noDatasets")}</p>
              ) : (showAllDatasets ? sets : sets.slice(0, 4)).map((set) => (
                <ListCard
                  key={set.id}
                  name={set.name}
                  icon={fileTypeIcon(set.name)}
                  side={
                    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                      <button type="button" className="button secondary" style={{ padding: "0 10px" }} onClick={() => openDataset(set)} aria-label={t("upload.viewDataset")}>
                        <i className="ti ti-eye" aria-hidden="true" />
                      </button>
                      <button type="button" className="button secondary" style={{ padding: "0 10px", color: "var(--text-danger, #ff4d4f)" }} onClick={() => deleteDataset(set)} aria-label={t("upload.deleteDataset")}>
                        <i className="ti ti-trash" aria-hidden="true" />
                      </button>
                    </div>
                  }
                >
                  <div className="list-meta dataset-card-meta">
                    <Badge tone="dim">{formatRowCount(set.case_count, t)}</Badge>
                    <span>{formatDatasetMeta(set, t)}</span>
                  </div>
                </ListCard>
              ))}
            </div>
            {sets.length > 4 && !showAllDatasets && (
              <div className="panel-header" style={{ justifyContent: "center" }}>
                <button type="button" className="link-button" onClick={() => setShowAllDatasets(true)}>
                  {t("upload.viewAll")}
                </button>
              </div>
            )}
          </aside>
        </div>
      </div>
      {viewingSet && (
        <Modal title={viewingSet.name} onClose={() => setViewingSet(null)} width={800}>
          <div style={{ padding: 24, display: "flex", flexDirection: "column", gap: 16 }}>
            {viewCasesLoading ? (
              <div style={{ display: "flex", alignItems: "center", gap: 10, color: "var(--text-muted)" }}>
                <i className="ti ti-loader" style={{ animation: "spin 2s linear infinite" }} /> {t("upload.loadingCases")}
              </div>
            ) : (
              <>
                <p style={{ margin: 0, color: "var(--text-muted)", fontSize: 14 }}>{t("upload.totalCases", { count: viewCases.length })}</p>
                <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                  {viewCases.slice(viewPage * CASES_PER_PAGE, (viewPage + 1) * CASES_PER_PAGE).map((c, i) => (
                    <div key={i} style={{ padding: 16, border: "1px solid var(--border)", borderRadius: 8, background: "var(--surface-3)" }}>
                      <div style={{ fontWeight: 600, marginBottom: 8, color: "var(--text)", fontSize: 13, textTransform: "uppercase", letterSpacing: "0.5px" }}>{t("upload.modalInputPrompt")}</div>
                      <pre style={{ margin: 0, whiteSpace: "pre-wrap", color: "var(--text-muted)", fontSize: 13, background: "var(--surface-2)", padding: 12, borderRadius: 6, border: "1px solid var(--border)" }}>{c.question}</pre>
                      {c.golden_answer && (
                        <>
                          <div style={{ fontWeight: 600, marginTop: 16, marginBottom: 8, color: "var(--text)", fontSize: 13, textTransform: "uppercase", letterSpacing: "0.5px" }}>{t("upload.modalExpectedOutput")}</div>
                          <pre style={{ margin: 0, whiteSpace: "pre-wrap", color: "var(--text-muted)", fontSize: 13, background: "var(--surface-2)", padding: 12, borderRadius: 6, border: "1px solid var(--border)" }}>{c.golden_answer}</pre>
                        </>
                      )}
                    </div>
                  ))}
                </div>
                {viewCases.length > CASES_PER_PAGE && (
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 16, paddingTop: 16, borderTop: "1px solid var(--border)" }}>
                    <Button disabled={viewPage === 0} onClick={() => setViewPage(p => p - 1)} variant="secondary">
                      <i className="ti ti-chevron-left" /> {t("common.previous")}
                    </Button>
                    <span style={{ color: "var(--text-muted)", fontSize: 14, fontWeight: 600 }}>{t("upload.pageOf", { page: viewPage + 1, total: Math.ceil(viewCases.length / CASES_PER_PAGE) })}</span>
                    <Button disabled={(viewPage + 1) * CASES_PER_PAGE >= viewCases.length} onClick={() => setViewPage(p => p + 1)} variant="secondary">
                      {t("common.next")} <i className="ti ti-chevron-right" />
                    </Button>
                  </div>
                )}
              </>
            )}
          </div>
        </Modal>
      )}
    </div>
  );
}
