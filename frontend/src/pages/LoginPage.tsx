import { FormEvent, useState } from "react";
import { useI18n } from "../i18n";

interface LoginPageProps {
  onLogin: (username: string, password: string) => Promise<void>;
}

export function LoginPage({ onLogin }: LoginPageProps) {
  const { t } = useI18n();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedUsername = username.trim();
    if (!trimmedUsername || !password) {
      setError(t("login.needCredentials"));
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      await onLogin(trimmedUsername, password);
    } catch {
      setError(t("login.invalid"));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        background: "var(--bg)",
        color: "var(--text)",
        padding: 24,
      }}
    >
      <form
        onSubmit={submit}
        style={{
          width: "min(420px, 100%)",
          border: "1px solid var(--border)",
          borderRadius: 16,
          padding: 28,
          background: "var(--panel)",
          boxShadow: "0 20px 60px rgba(15, 23, 42, 0.12)",
        }}
      >
        <div style={{ marginBottom: 20 }}>
          <div style={{ color: "var(--text-muted)", fontSize: 13, marginBottom: 8 }}>
            {t("login.brand")}
          </div>
          <h1 style={{ margin: 0, fontSize: 28 }}>{t("login.title")}</h1>
          <p style={{ margin: "10px 0 0", color: "var(--text-muted)", lineHeight: 1.5 }}>
            {t("login.subtitle")}
          </p>
        </div>

        <label
          htmlFor="username"
          style={{ display: "block", fontSize: 13, fontWeight: 600, marginBottom: 8 }}
        >
          {t("login.username")}
        </label>
        <input
          id="username"
          type="text"
          value={username}
          onChange={(event) => {
            setUsername(event.target.value);
            setError("");
          }}
          autoFocus
          autoComplete="username"
          style={{
            width: "100%",
            boxSizing: "border-box",
            border: "1px solid var(--border)",
            borderRadius: 10,
            padding: "12px 14px",
            fontSize: 15,
            color: "var(--text)",
            background: "var(--panel)",
          }}
        />
        <label
          htmlFor="password"
          style={{ display: "block", fontSize: 13, fontWeight: 600, margin: "14px 0 8px" }}
        >
          {t("login.password")}
        </label>
        <input
          id="password"
          type="password"
          value={password}
          onChange={(event) => {
            setPassword(event.target.value);
            setError("");
          }}
          autoComplete="current-password"
          style={{
            width: "100%",
            boxSizing: "border-box",
            border: "1px solid var(--border)",
            borderRadius: 10,
            padding: "12px 14px",
            fontSize: 15,
            color: "var(--text)",
            background: "var(--panel)",
          }}
        />
        {error && (
          <div role="alert" style={{ marginTop: 10, color: "var(--err)", fontSize: 13 }}>
            {error}
          </div>
        )}

        <button
          type="submit"
          style={{
            marginTop: 18,
            width: "100%",
            border: 0,
            borderRadius: 10,
            padding: "12px 16px",
            color: "#fff",
            background: "var(--accent)",
            fontWeight: 700,
            cursor: "pointer",
          }}
          disabled={submitting}
        >
          {submitting ? t("login.signingIn") : t("login.continue")}
        </button>
      </form>
    </div>
  );
}
