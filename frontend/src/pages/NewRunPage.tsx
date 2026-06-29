import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import type { EvalSet, Repo, Target } from "../types";
import { Button, Field, PageTopbar, Select } from "../components/ui";
import { useI18n } from "../i18n";
import { mergeAnalysisInstructions, mergeJudgeInstructions } from "../judgeDimensions";

export function NewRunPage() {
  const { t, lang } = useI18n();
  const nav = useNavigate();
  const [sets, setSets] = useState<EvalSet[]>([]);
  const [targets, setTargets] = useState<Target[]>([]);
  const [repos, setRepos] = useState<Repo[]>([]);
  const [evalSetId, setEvalSetId] = useState<number | "">("");
  const [targetId, setTargetId] = useState<number | "">("");
  const [models, setModels] = useState<string[]>([]);
  const [model, setModel] = useState("");
  const [judgePrompt, setJudgePrompt] = useState("");
  const [analysisModel, setAnalysisModel] = useState("");
  const [analysisPrompt, setAnalysisPrompt] = useState("");
  const [repoId, setRepoId] = useState("");
  const [autoAnalyze, setAutoAnalyze] = useState(true);
  const [concurrency, setConcurrency] = useState(10);
  const [passThresholdPct, setPassThresholdPct] = useState(80);
  const [err, setErr] = useState("");
  const [launching, setLaunching] = useState(false);

  useEffect(() => {
    api.listEvalSets().then((list) => {
      setSets(list);
      if (list[0]) setEvalSetId(list[0].id);
    }).catch(() => setSets([]));
    api.listTargets().then((list) => {
      setTargets(list);
      if (list[0]) setTargetId(list[0].id);
    }).catch(() => setTargets([]));
    api.listRepos().then((list) => {
      setRepos(list.filter((repo) => repo.clone_status === "ready"));
    }).catch(() => setRepos([]));
    api.listModels().then((catalog) => {
      setModels(catalog.models);
      setModel(catalog.default_judge_model);
      setAnalysisModel(catalog.default_analysis_model);
    }).catch(() => setModels([]));
  }, []);

  async function launch() {
    if (launching) return;
    if (evalSetId === "" || targetId === "") {
      setErr(t("newrun.pickSetAndTarget"));
      return;
    }
    setLaunching(true);
    setErr("");
    try {
      const { run_id } = await api.createRun({
        eval_set_id: Number(evalSetId),
        target_config_id: Number(targetId),
        judge: {
          provider_model: model,
          prompt_version: "v1",
          temperature: 0,
          instructions: mergeJudgeInstructions(lang, judgePrompt),
        },
        concurrency,
        pass_threshold: passThresholdPct / 20,
        repo_id: repoId === "" ? null : Number(repoId),
        auto_analyze: autoAnalyze,
        analysis_model: analysisModel.trim() || null,
        analysis_prompt: mergeAnalysisInstructions(lang, analysisPrompt),
        analysis_locale: lang,
      });
      nav(`/runs/${run_id}`);
    } catch (e) {
      setErr(String(e));
      setLaunching(false);
    }
  }

  function modelOptions(selected: string): string[] {
    const all = selected && !models.includes(selected) ? [selected, ...models] : models;
    return all;
  }

  return (
    <div className="page-shell">
      <PageTopbar title={t("newrun.topbar")} />

      <div className="workspace wide">
        <div className="page-intro">
          <div>
            <h1>{t("newrun.title")}</h1>
            <p>{t("newrun.subtitle")}</p>
          </div>
        </div>

        <div className="new-run-layout" style={{ display: "grid", gridTemplateColumns: "minmax(470px, 1fr) minmax(360px, 0.9fr)", gap: 20 }}>
          <section className="panel" style={{ minHeight: 560 }}>
            <div className="panel-header">
              <h2 className="panel-title">
                <i className="ti ti-braces" aria-hidden="true" />
                {t("newrun.coreConfig")}
              </h2>
            </div>
            <div className="panel-body">
              <div className="form-stack">
                <Field label={t("newrun.selectEvalSet")} hint={t("newrun.selectEvalSetHint")}>
                  <Select
                    value={String(evalSetId)}
                    onChange={(value) => setEvalSetId(Number(value))}
                    placeholder={t("newrun.chooseDataset")}
                  >
                    {sets.map((set) => (
                      <option key={set.id} value={set.id}>{set.name}</option>
                    ))}
                  </Select>
                </Field>

                <Field label={t("newrun.selectTarget")}>
                  <Select
                    value={String(targetId)}
                    onChange={(value) => setTargetId(Number(value))}
                    placeholder={t("newrun.chooseTarget")}
                  >
                    {targets.map((target) => (
                      <option key={target.id} value={target.id}>{target.name}</option>
                    ))}
                  </Select>
                </Field>
              </div>
            </div>
          </section>

          <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
            <section className="panel">
              <div className="panel-header">
                <h2 className="panel-title">
                  <i className="ti ti-gavel" style={{ color: "var(--ok)" }} aria-hidden="true" />
                  {t("newrun.judgeSettings")}
                </h2>
              </div>
              <div className="panel-body form-stack">
                <Field label={t("newrun.judgeModel")} hint={t("newrun.judgeModelHint")}>
                  <Select
                    value={model}
                    onChange={setModel}
                    placeholder={t("newrun.selectJudgeModel")}
                  >
                    {modelOptions(model).map((m) => (
                      <option key={m} value={m}>{m}</option>
                    ))}
                  </Select>
                </Field>
                <Field
                  label={t("newrun.judgePrompt")}
                  hint={t("newrun.judgePromptHint")}
                >
                  <textarea
                    value={judgePrompt}
                    onChange={(e) => setJudgePrompt(e.target.value)}
                    placeholder={t("newrun.judgePromptPlaceholder")}
                    rows={4}
                    maxLength={4000}
                  />
                </Field>
              </div>
            </section>

            <section className="panel">
              <div className="panel-header">
                <h2 className="panel-title">
                  <i className="ti ti-chart-bar" aria-hidden="true" />
                  {t("newrun.analyzeSettings")}
                </h2>
              </div>
              <div className="panel-body form-stack">
                <Field label={t("newrun.analysisModel")} hint={t("newrun.analysisModelHint")}>
                  <Select
                    value={analysisModel}
                    onChange={setAnalysisModel}
                    placeholder={t("newrun.selectAnalysisModel")}
                  >
                    {modelOptions(analysisModel).map((m) => (
                      <option key={m} value={m}>{m}</option>
                    ))}
                  </Select>
                </Field>
                <Field
                  label={t("newrun.analysisPrompt")}
                  hint={t("newrun.analysisPromptHint")}
                >
                  <textarea
                    value={analysisPrompt}
                    onChange={(e) => setAnalysisPrompt(e.target.value)}
                    placeholder={t("newrun.analysisPromptPlaceholder")}
                    rows={4}
                    maxLength={4000}
                  />
                </Field>
                <Field label={t("newrun.repo")} hint={t("newrun.repoHint")}>
                  <Select value={repoId} onChange={setRepoId}>
                    <option value="">{t("common.none")}</option>
                    {repos.map((repo) => (
                      <option key={repo.id} value={repo.id}>{repo.name ?? repo.git_url}</option>
                    ))}
                  </Select>
                </Field>
                <label style={{ display: "flex", alignItems: "center", gap: 8, color: "var(--text-muted)", fontWeight: 800 }}>
                  <input
                    type="checkbox"
                    checked={autoAnalyze}
                    onChange={(e) => setAutoAnalyze(e.target.checked)}
                    style={{ width: 20, height: 20 }}
                  />
                  {t("newrun.autoAnalyze")}
                </label>
              </div>
            </section>

            <section className="panel">
              <div className="panel-header">
                <h2 className="panel-title">
                  <i className="ti ti-adjustments-horizontal" style={{ color: "var(--pending)" }} aria-hidden="true" />
                  {t("newrun.runParams")}
                </h2>
              </div>
              <div className="panel-body">
                <div className="form-grid">
                  <Field label={t("newrun.concurrency")} hint={t("newrun.concurrencyHint")}>
                    <input
                      type="number"
                      value={concurrency}
                      onChange={(e) => setConcurrency(Number(e.target.value))}
                    />
                  </Field>
                  <Field label={t("newrun.passThreshold")} hint={t("newrun.passThresholdHint")}>
                    <input
                      type="number"
                      value={passThresholdPct}
                      onChange={(e) => setPassThresholdPct(Number(e.target.value))}
                    />
                  </Field>
                </div>
              </div>
            </section>
          </div>
        </div>

        <div className="bottom-actions" style={{ marginTop: 22 }}>
          <Button variant="secondary" onClick={() => nav("/")}>{t("common.cancel")}</Button>
          <Button onClick={launch} disabled={launching}>
            <i className="ti ti-rocket" aria-hidden="true" />
            {launching ? t("newrun.launching") : t("newrun.launchRun")}
          </Button>
          {err && <span style={{ color: "var(--err)", alignSelf: "center" }}>{err}</span>}
        </div>
      </div>
    </div>
  );
}
