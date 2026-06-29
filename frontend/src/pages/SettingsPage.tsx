import { useEffect, useState } from "react";
import { api } from "../api";
import type { AppSettings, AppSettingsUpdate } from "../types";
import { Badge, Button, Field, PageTopbar, Select } from "../components/ui";
import { useI18n } from "../i18n";

type FormState = {
  judge_llm_model: string;
  analyze_llm_model: string;
  pass_threshold: string;
  judge_api_key_env: string;
  llm_api_base: string;
  run_job_timeout: string;
  analyze_job_timeout: string;
  target_request_timeout: string;
  analyze_concurrency: string;
};

function settingsToForm(s: AppSettings): FormState {
  return {
    judge_llm_model: s.judge_llm_model,
    analyze_llm_model: s.analyze_llm_model,
    pass_threshold: String(s.pass_threshold),
    judge_api_key_env: s.judge_api_key_env,
    llm_api_base: s.llm_api_base ?? "",
    run_job_timeout: String(s.run_job_timeout),
    analyze_job_timeout: String(s.analyze_job_timeout),
    target_request_timeout: String(s.target_request_timeout),
    analyze_concurrency: String(s.analyze_concurrency),
  };
}

function diffPayload(form: FormState, base: AppSettings): AppSettingsUpdate {
  const baseForm = settingsToForm(base);
  const out: AppSettingsUpdate = {};
  if (form.judge_llm_model !== baseForm.judge_llm_model) out.judge_llm_model = form.judge_llm_model;
  if (form.analyze_llm_model !== baseForm.analyze_llm_model) out.analyze_llm_model = form.analyze_llm_model;
  if (form.pass_threshold !== baseForm.pass_threshold) out.pass_threshold = Number(form.pass_threshold);
  if (form.judge_api_key_env !== baseForm.judge_api_key_env) out.judge_api_key_env = form.judge_api_key_env;
  if (form.llm_api_base !== baseForm.llm_api_base) out.llm_api_base = form.llm_api_base;
  if (form.run_job_timeout !== baseForm.run_job_timeout) out.run_job_timeout = Number(form.run_job_timeout);
  if (form.analyze_job_timeout !== baseForm.analyze_job_timeout) out.analyze_job_timeout = Number(form.analyze_job_timeout);
  if (form.target_request_timeout !== baseForm.target_request_timeout) out.target_request_timeout = Number(form.target_request_timeout);
  if (form.analyze_concurrency !== baseForm.analyze_concurrency) out.analyze_concurrency = Number(form.analyze_concurrency);
  return out;
}

export function SettingsPage() {
  const { t } = useI18n();
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [models, setModels] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.getSettings(), api.listModels().then((c) => c.models).catch(() => [] as string[])])
      .then(([s, modelList]) => {
        if (cancelled) return;
        setSettings(s);
        setForm(settingsToForm(s));
        setModels(modelList);
        setLoading(false);
      })
      .catch((e) => {
        if (cancelled) return;
        setErr(String(e));
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  function update<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => (prev ? { ...prev, [key]: value } : prev));
    setMsg("");
    setErr("");
  }

  function modelOptions(selected: string): string[] {
    return selected && !models.includes(selected) ? [selected, ...models] : models;
  }

  async function save() {
    if (!form || !settings) return;
    const payload = diffPayload(form, settings);
    if (Object.keys(payload).length === 0) {
      setMsg(t("settings.noChanges"));
      return;
    }
    setSaving(true);
    setMsg("");
    setErr("");
    try {
      const next = await api.updateSettings(payload);
      setSettings(next);
      setForm(settingsToForm(next));
      setMsg(t("settings.saved"));
    } catch (e) {
      setErr(String(e));
    } finally {
      setSaving(false);
    }
  }

  function reset() {
    if (settings) setForm(settingsToForm(settings));
    setMsg("");
    setErr("");
  }

  const dirty = !!(form && settings) && Object.keys(diffPayload(form, settings)).length > 0;

  return (
    <div className="page-shell">
      <PageTopbar title={t("settings.topbar")} />

      <div className="workspace wide">
        <div className="page-intro">
          <div>
            <h1>{t("settings.title")}</h1>
            <p>{t("settings.subtitle")}</p>
          </div>
        </div>

        {loading || !form || !settings ? (
          <div style={{ color: "var(--text-muted)", padding: 24 }}>
            <i className="ti ti-loader" style={{ animation: "spin 2s linear infinite" }} aria-hidden="true" /> {t("settings.loading")}
          </div>
        ) : (
          <>
            <div className="new-run-layout" style={{ display: "grid", gridTemplateColumns: "minmax(470px, 1fr) minmax(360px, 0.9fr)", gap: 20 }}>
              <section className="panel">
                <div className="panel-header">
                  <h2 className="panel-title">
                    <i className="ti ti-adjustments" aria-hidden="true" />
                    {t("settings.defaults")}
                  </h2>
                </div>
                <div className="panel-body form-stack">
                  <Field label={t("settings.judgeModel")} hint={t("settings.judgeModelHint")}>
                    <Select value={form.judge_llm_model} onChange={(v) => update("judge_llm_model", v)} placeholder={t("settings.selectJudgeModel")}>
                      {modelOptions(form.judge_llm_model).map((m) => (
                        <option key={m} value={m}>{m}</option>
                      ))}
                    </Select>
                  </Field>
                  <Field label={t("settings.analysisModel")} hint={t("settings.analysisModelHint")}>
                    <Select value={form.analyze_llm_model} onChange={(v) => update("analyze_llm_model", v)} placeholder={t("settings.selectAnalysisModel")}>
                      {modelOptions(form.analyze_llm_model).map((m) => (
                        <option key={m} value={m}>{m}</option>
                      ))}
                    </Select>
                  </Field>
                  <Field label={t("settings.passThreshold")} hint={t("settings.passThresholdHint")}>
                    <input
                      type="number"
                      min={0}
                      max={5}
                      step={0.1}
                      value={form.pass_threshold}
                      onChange={(e) => update("pass_threshold", e.target.value)}
                    />
                  </Field>
                </div>
              </section>

              <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
                <section className="panel">
                  <div className="panel-header">
                    <h2 className="panel-title">
                      <i className="ti ti-key" style={{ color: "var(--ok)" }} aria-hidden="true" />
                      {t("settings.apiProvider")}
                    </h2>
                  </div>
                  <div className="panel-body form-stack">
                    <Field label={t("settings.apiKeyEnv")} hint={t("settings.apiKeyEnvHint")}>
                      <input
                        type="text"
                        value={form.judge_api_key_env}
                        onChange={(e) => update("judge_api_key_env", e.target.value)}
                        placeholder="OPENAI_API_KEY"
                      />
                    </Field>
                    <Field label={t("settings.baseUrl")} hint={t("settings.baseUrlHint")}>
                      <input
                        type="text"
                        value={form.llm_api_base}
                        onChange={(e) => update("llm_api_base", e.target.value)}
                        placeholder="https://api.openai.com/v1"
                      />
                    </Field>
                  </div>
                </section>

                <section className="panel">
                  <div className="panel-header">
                    <h2 className="panel-title">
                      <i className="ti ti-clock" style={{ color: "var(--pending)" }} aria-hidden="true" />
                      {t("settings.jobLimits")}
                    </h2>
                  </div>
                  <div className="panel-body">
                    <div className="form-grid">
                      <Field label={t("settings.runTimeout")} hint={t("settings.runTimeoutHint")}>
                        <input
                          type="number"
                          min={30}
                          max={86400}
                          value={form.run_job_timeout}
                          onChange={(e) => update("run_job_timeout", e.target.value)}
                        />
                      </Field>
                      <Field label={t("settings.analyzeTimeout")} hint={t("settings.analyzeTimeoutHint")}>
                        <input
                          type="number"
                          min={30}
                          max={86400}
                          value={form.analyze_job_timeout}
                          onChange={(e) => update("analyze_job_timeout", e.target.value)}
                        />
                      </Field>
                      <Field label={t("settings.targetTimeout")} hint={t("settings.targetTimeoutHint")}>
                        <input
                          type="number"
                          min={30}
                          max={86400}
                          value={form.target_request_timeout}
                          onChange={(e) => update("target_request_timeout", e.target.value)}
                        />
                      </Field>
                      <Field label={t("settings.analyzeConcurrency")} hint={t("settings.analyzeConcurrencyHint")}>
                        <input
                          type="number"
                          min={1}
                          max={32}
                          value={form.analyze_concurrency}
                          onChange={(e) => update("analyze_concurrency", e.target.value)}
                        />
                      </Field>
                    </div>
                  </div>
                </section>

                <section className="panel">
                  <div className="panel-header">
                    <h2 className="panel-title">
                      <i className="ti ti-server" aria-hidden="true" />
                      {t("settings.system")}
                    </h2>
                    <Badge tone="dim">{t("settings.readOnly")}</Badge>
                  </div>
                  <div className="panel-body form-stack">
                    <Field label={t("settings.databaseUrl")} hint={t("settings.databaseUrlHint")}>
                      <input type="text" value={settings.system.database_url} disabled readOnly />
                    </Field>
                    <Field label={t("settings.redisUrl")} hint={t("settings.redisUrlHint")}>
                      <input type="text" value={settings.system.redis_url} disabled readOnly />
                    </Field>
                    <div className="field">
                      <label>{t("settings.apiKeyStatus")}</label>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        {settings.system.judge_api_key_configured ? (
                          <Badge tone="ok">{t("settings.configured")}</Badge>
                        ) : (
                          <Badge tone="err">{t("settings.notSet")}</Badge>
                        )}
                        <span className="field-hint" style={{ marginTop: 0 }}>
                          {t("settings.envVarPrefix")} <code className="mono">{form.judge_api_key_env || "OPENAI_API_KEY"}</code>{" "}
                          {settings.system.judge_api_key_configured ? t("settings.envVarPresent") : t("settings.envVarMissing")}
                        </span>
                      </div>
                    </div>
                  </div>
                </section>
              </div>
            </div>

            <div className="bottom-actions" style={{ marginTop: 22 }}>
              <Button variant="secondary" onClick={reset} disabled={!dirty || saving}>{t("settings.reset")}</Button>
              <Button onClick={save} disabled={!dirty || saving}>
                <i className="ti ti-device-floppy" aria-hidden="true" />
                {saving ? t("settings.saving") : t("settings.saveChanges")}
              </Button>
              {msg && <span style={{ color: "var(--ok)", alignSelf: "center" }}>{msg}</span>}
              {err && <span style={{ color: "var(--err)", alignSelf: "center" }}>{err}</span>}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
