import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import type { UserAccount } from "../types";
import { Button, Field, PageTopbar } from "../components/ui";
import { useI18n } from "../i18n";

export function UsersPage() {
  const { t } = useI18n();
  const [users, setUsers] = useState<UserAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ username: "", password: "", is_admin: false });

  async function reload() {
    const rows = await api.listUsers();
    setUsers(rows);
  }

  useEffect(() => {
    reload()
      .catch((e) => setErr(String(e)))
      .finally(() => setLoading(false));
  }, []);

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setCreating(true);
    setMsg("");
    setErr("");
    try {
      await api.createUser({
        username: form.username.trim(),
        password: form.password,
        is_admin: form.is_admin,
        is_active: true,
      });
      setForm({ username: "", password: "", is_admin: false });
      await reload();
      setMsg(t("users.created"));
    } catch (e) {
      setErr(String(e));
    } finally {
      setCreating(false);
    }
  }

  async function toggleActive(user: UserAccount) {
    setMsg("");
    setErr("");
    try {
      await api.updateUser(user.id, { is_active: !user.is_active });
      await reload();
      setMsg(t("users.updated", { username: user.username }));
    } catch (e) {
      setErr(String(e));
    }
  }

  async function toggleAdmin(user: UserAccount) {
    setMsg("");
    setErr("");
    try {
      await api.updateUser(user.id, { is_admin: !user.is_admin });
      await reload();
      setMsg(t("users.updated", { username: user.username }));
    } catch (e) {
      setErr(String(e));
    }
  }

  return (
    <div className="page-shell">
      <PageTopbar title={t("users.topbar")} />

      <div className="workspace wide">
        <div className="page-intro">
          <div>
            <h1>{t("users.title")}</h1>
            <p>{t("users.subtitle")}</p>
          </div>
        </div>

        {loading ? (
          <p style={{ color: "var(--text-muted)", padding: 24 }}>{t("users.loading")}</p>
        ) : (
          <>
            <section className="panel" style={{ marginBottom: 20 }}>
              <div className="panel-header">
                <h2 className="panel-title">{t("users.createUser")}</h2>
              </div>
              <form className="panel-body form-stack" onSubmit={handleCreate}>
                <Field label={t("users.username")}>
                  <input
                    id="username"
                    value={form.username}
                    onChange={(e) => setForm((prev) => ({ ...prev, username: e.target.value }))}
                    autoComplete="off"
                  />
                </Field>
                <Field label={t("users.password")}>
                  <input
                    id="password"
                    type="password"
                    value={form.password}
                    onChange={(e) => setForm((prev) => ({ ...prev, password: e.target.value }))}
                    autoComplete="new-password"
                  />
                </Field>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 8, color: "var(--text-muted)" }}>
                  <input
                    type="checkbox"
                    checked={form.is_admin}
                    onChange={(e) => setForm((prev) => ({ ...prev, is_admin: e.target.checked }))}
                  />
                  {t("users.administrator")}
                </label>
                <div>
                  <Button type="submit" disabled={creating}>
                    {creating ? t("users.creating") : t("users.create")}
                  </Button>
                </div>
              </form>
            </section>

            <section className="panel table-panel">
              <div className="panel-header">
                <h2 className="panel-title">{t("users.accounts")}</h2>
              </div>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>{t("users.colUsername")}</th>
                      <th>{t("users.colRole")}</th>
                      <th>{t("users.colStatus")}</th>
                      <th>{t("users.colActions")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((user) => (
                      <tr key={user.id}>
                        <td>{user.username}</td>
                        <td>{user.is_admin ? t("users.administrator") : t("users.member")}</td>
                        <td>{user.is_active ? t("users.activeStatus") : t("users.disabledStatus")}</td>
                        <td style={{ display: "flex", gap: 8 }}>
                          <Button variant="secondary" onClick={() => toggleAdmin(user)}>
                            {user.is_admin ? t("users.removeAdmin") : t("users.makeAdmin")}
                          </Button>
                          <Button variant="secondary" onClick={() => toggleActive(user)}>
                            {user.is_active ? t("users.disable") : t("users.enable")}
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}

        {msg && <p style={{ color: "var(--ok)", marginTop: 16 }}>{msg}</p>}
        {err && <p style={{ color: "var(--err)", marginTop: 16 }}>{err}</p>}
      </div>
    </div>
  );
}
