import { useEffect, useState } from "react";
import { api } from "../api";
import type { Target } from "../types";
import { Badge, Button, Field, ListCard, PageTopbar } from "../components/ui";
import { useI18n } from "../i18n";
import type { TransKey } from "../i18n";

type TargetRow = Target & { token_env?: string | null };
type AuthMode = "none" | "env" | "direct";

type TFn = (key: TransKey, params?: Record<string, string | number>) => string;

function shortUrl(target: TargetRow) {
  const url = target.base_url;
  return url.length > 42 ? `${url.slice(0, 39)}...` : url;
}

function authModeFor(target: TargetRow): AuthMode {
  if (target.auth_source === "direct") return "direct";
  if (target.auth_source === "env" || target.token_env) return "env";
  return "none";
}

function authLabel(target: TargetRow, t: TFn) {
  const mode = authModeFor(target);
  if (mode === "direct") return target.token_masked || t("targets.storedToken");
  if (mode === "env") return target.token_env || t("targets.envVar");
  return t("targets.noAuthLabel");
}

export function TargetsPage() {
  const { t } = useI18n();
  const [targets, setTargets] = useState<TargetRow[]>([]);
  const [name, setName] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [endpointPath, setEndpointPath] = useState("/v1/chat/completions");
  const [authMode, setAuthMode] = useState<AuthMode>("none");
  const [tokenEnv, setTokenEnv] = useState("");
  const [directToken, setDirectToken] = useState("");
  const [editingTarget, setEditingTarget] = useState<TargetRow | null>(null);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const refresh = () => api.listTargets().then((t) => setTargets(t as TargetRow[])).catch(() => {});

  useEffect(() => {
    refresh();
  }, []);

  async function deleteTarget(target: TargetRow) {
    if (!window.confirm(t("targets.confirmDelete", { name: target.name }))) return;
    setErr("");
    setMsg("");
    try {
      await api.deleteTarget(target.id);
      refresh();
    } catch (e) {
      setErr(String(e));
    }
  }

  function resetForm() {
    setName("");
    setBaseUrl("");
    setEndpointPath("/v1/chat/completions");
    setAuthMode("none");
    setTokenEnv("");
    setDirectToken("");
    setEditingTarget(null);
  }

  function editTarget(target: TargetRow) {
    setErr("");
    setMsg("");
    setEditingTarget(target);
    setName(target.name);
    setBaseUrl(target.base_url);
    setEndpointPath(target.endpoint_path);
    setAuthMode(authModeFor(target));
    setTokenEnv(target.token_env || "");
    setDirectToken("");
  }

  function buildAuth() {
    if (authMode === "none") {
      return { type: "none", header_name: "Authorization", token_env: null, token: null };
    }
    if (authMode === "env") {
      const env = tokenEnv.trim();
      if (!env) {
        setErr(t("targets.tokenEnvRequired"));
        return null;
      }
      return { type: "bearer", header_name: "Authorization", token_env: env, token: null };
    }

    const token = directToken.trim();
    if (!token && (!editingTarget || authModeFor(editingTarget) !== "direct")) {
      setErr(t("targets.bearerRequired"));
      return null;
    }
    return {
      type: "bearer",
      header_name: "Authorization",
      token_env: null,
      ...(token ? { token } : {}),
    };
  }

  async function save() {
    setErr("");
    setMsg("");
    const auth = buildAuth();
    if (!auth) return;
    const cfg = {
      name,
      base_url: baseUrl,
      endpoint_path: endpointPath,
      method: "POST",
      auth,
      request_template: {
        message: "{{turns[-1].content}}",
        region: "{{metadata.region}}",
      },
      response_extractor: {
        answer: "$.answer",
        extra: { should_escalate: "$.should_escalate" },
      },
    };
    try {
      if (editingTarget) {
        await api.updateTarget(editingTarget.id, cfg);
        setMsg(t("targets.updated", { name }));
      } else {
        await api.createTarget(cfg);
        setMsg(t("targets.created", { name }));
      }
      resetForm();
      refresh();
    } catch (e) {
      setErr(String(e));
    }
  }

  return (
    <div className="page-shell">
      <PageTopbar title={t("targets.topbar")} />

      <div className="workspace wide">
        <div className="page-intro" style={{ marginBottom: 22 }}>
          <div>
            <h1>{t("targets.title")}</h1>
            <p>{t("targets.subtitle")}</p>
          </div>
        </div>

        <div className="grid-2 compact">
          <section className="panel" style={{ borderTop: "2px solid var(--accent)" }}>
            <div className="panel-header">
              <h2 className="panel-title">
                <i className="ti ti-square-plus" aria-hidden="true" />
                {editingTarget ? t("targets.edit") : t("targets.create")}
              </h2>
              {editingTarget && <Badge tone="accent">{t("targets.editing", { name: editingTarget.name })}</Badge>}
            </div>
            <div className="panel-body">
              <div className="form-stack">
                <Field label={t("targets.name")}>
                  <input
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder={t("targets.namePlaceholder")}
                  />
                </Field>
                <Field label={t("targets.baseUrl")}>
                  <input
                    type="text"
                    value={baseUrl}
                    onChange={(e) => setBaseUrl(e.target.value)}
                    placeholder="https://api.example.com"
                  />
                </Field>
                <Field label={t("targets.endpointPath")}>
                  <input
                    type="text"
                    value={endpointPath}
                    onChange={(e) => setEndpointPath(e.target.value)}
                    placeholder="/api/v1/chat"
                  />
                </Field>
                <Field label={t("targets.authMode")} hint={t("targets.authModeHint")}>
                  <select className="select" value={authMode} onChange={(e) => setAuthMode(e.target.value as AuthMode)}>
                    <option value="none">{t("targets.authNone")}</option>
                    <option value="direct">{t("targets.authDirect")}</option>
                    <option value="env">{t("targets.authEnv")}</option>
                  </select>
                </Field>
                {authMode === "direct" && (
                  <Field
                    label={t("targets.bearerToken")}
                    hint={editingTarget && authModeFor(editingTarget) === "direct" && editingTarget.token_masked
                      ? t("targets.bearerKeep", { masked: editingTarget.token_masked })
                      : t("targets.bearerHint")}
                  >
                    <textarea
                      className="mono"
                      value={directToken}
                      onChange={(e) => setDirectToken(e.target.value)}
                      placeholder={t("targets.bearerPlaceholder")}
                      rows={3}
                    />
                  </Field>
                )}
                {authMode === "env" && (
                  <Field label={t("targets.tokenEnv")} hint={t("targets.tokenEnvHint")}>
                    <input
                      className="mono"
                      type="text"
                      value={tokenEnv}
                      onChange={(e) => setTokenEnv(e.target.value)}
                      placeholder={t("targets.tokenEnvPlaceholder")}
                    />
                  </Field>
                )}
                <div className="divider" />
                <div className="actions-row">
                  {editingTarget && (
                    <Button variant="secondary" onClick={resetForm}>
                      {t("common.cancel")}
                    </Button>
                  )}
                  <Button onClick={save} ariaLabel={editingTarget ? t("targets.updateAria") : t("targets.saveAria")}>
                  <i className="ti ti-device-floppy" aria-hidden="true" />
                    {editingTarget ? t("targets.updateTarget") : t("targets.saveTarget")}
                  </Button>
                </div>
                {msg && <span style={{ color: "var(--ok)" }}>{msg}</span>}
                {err && <span style={{ color: "var(--err)" }}>{err}</span>}
              </div>
            </div>
          </section>

          <aside className="panel" style={{ minHeight: 440 }}>
            <div className="panel-header">
              <h2 className="panel-title">
                <i className="ti ti-table" style={{ color: "var(--ok)" }} aria-hidden="true" />
                {t("targets.configured")}
              </h2>
              <Badge tone="dim">{t("common.total", { count: targets.length })}</Badge>
            </div>
            <div className="panel-body list-stack">
              {targets.length === 0 ? (
                <p className="section-subtitle" style={{ margin: 0, fontSize: 13 }}>{t("targets.noTargets")}</p>
              ) : targets.map((target) => (
                <ListCard
                  key={target.id}
                  name={target.name}
                  icon="ti-point-filled"
                  meta=""
                  side={(
                    <div className="target-card-actions">
                      <button
                        type="button"
                        className="button secondary"
                        style={{ padding: "0 10px" }}
                        onClick={() => editTarget(target)}
                        aria-label={t("targets.editAria")}
                      >
                        <i className="ti ti-pencil" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        className="button secondary"
                        style={{ padding: "0 10px", color: "var(--text-danger, #ff4d4f)" }}
                        onClick={() => deleteTarget(target)}
                        aria-label={t("targets.deleteAria")}
                      >
                        <i className="ti ti-trash" aria-hidden="true" />
                      </button>
                    </div>
                  )}
                >
                  <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1fr)", gap: 12, marginTop: 16 }}>
                    <div style={{ minWidth: 0 }}>
                      <div className="list-meta" style={{ textTransform: "uppercase", fontSize: 12 }}>{t("targets.colBaseUrl")}</div>
                      <div className="mono list-meta" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{shortUrl(target)}</div>
                    </div>
                    <div style={{ minWidth: 0 }}>
                      <div className="list-meta" style={{ textTransform: "uppercase", fontSize: 12 }}>{t("targets.colPath")}</div>
                      <div className="mono list-meta" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{target.endpoint_path}</div>
                    </div>
                  </div>
                  <div className="divider" />
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span className="list-meta" style={{ textTransform: "uppercase", fontSize: 12 }}>{t("targets.colAuth")}</span>
                    <span className="target-auth-chip mono" title={authLabel(target, t)}>{authLabel(target, t)}</span>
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
