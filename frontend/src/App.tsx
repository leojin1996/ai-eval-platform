import { useEffect, useState } from "react";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { UploadPage } from "./pages/UploadPage";
import { TargetsPage } from "./pages/TargetsPage";
import { NewRunPage } from "./pages/NewRunPage";
import { RunPage } from "./pages/RunPage";
import { RunsPage } from "./pages/RunsPage";
import { MonitoringPage } from "./pages/MonitoringPage";
import { ReposPage } from "./pages/ReposPage";
import { ComparePage } from "./pages/ComparePage";
import { SettingsPage } from "./pages/SettingsPage";
import { UsersPage } from "./pages/UsersPage";
import { LoginPage } from "./pages/LoginPage";
import { Layout } from "./components/Layout";
import { api, AUTH_INVALID_EVENT } from "./api";
import type { CurrentUser } from "./types";
import { useI18n } from "./i18n";

export function App() {
  const { t } = useI18n();
  const [currentUser, setCurrentUser] = useState<CurrentUser | null>(null);
  const [authEnabled, setAuthEnabled] = useState(true);
  const [checkingAuth, setCheckingAuth] = useState(true);

  useEffect(() => {
    function handleInvalidAuth() {
      setCurrentUser(null);
      setAuthEnabled(true);
      setCheckingAuth(false);
      window.history.replaceState({}, "", "/");
    }
    window.addEventListener(AUTH_INVALID_EVENT, handleInvalidAuth);
    return () => window.removeEventListener(AUTH_INVALID_EVENT, handleInvalidAuth);
  }, []);

  useEffect(() => {
    let cancelled = false;
    setCheckingAuth(true);
    api.me()
      .then((status) => {
        if (!cancelled) {
          setAuthEnabled(status.auth_enabled);
          setCurrentUser(status.user);
          setCheckingAuth(false);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAuthEnabled(true);
          setCurrentUser(null);
          setCheckingAuth(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  async function login(username: string, password: string) {
    const status = await api.login(username, password);
    setAuthEnabled(status.auth_enabled);
    setCurrentUser(status.user);
  }

  async function logout() {
    try {
      await api.logout();
    } finally {
      setCurrentUser(null);
      setAuthEnabled(true);
      window.history.replaceState({}, "", "/");
    }
  }

  if (checkingAuth) {
    return <p style={{ padding: 24 }}>{t("app.loading")}</p>;
  }

  if (authEnabled && !currentUser) {
    return <LoginPage onLogin={login} />;
  }

  const sidebarUser = currentUser ?? (!authEnabled ? { id: 0, username: "local", is_admin: false } : null);

  return (
    <BrowserRouter>
      <Layout currentUser={sidebarUser} onLogout={authEnabled && currentUser ? logout : undefined}>
        <Routes>
          <Route path="/" element={<RunsPage />} />
          <Route path="/monitoring" element={<MonitoringPage />} />
          <Route path="/upload" element={<UploadPage />} />
          <Route path="/datasets" element={<UploadPage />} />
          <Route path="/targets" element={<TargetsPage />} />
          <Route path="/repos" element={<ReposPage />} />
          <Route path="/new-run" element={<NewRunPage />} />
          <Route path="/runs/:id" element={<RunPage />} />
          <Route path="/compare" element={<ComparePage />} />
          <Route path="/settings" element={<SettingsPage />} />
          {currentUser?.is_admin && <Route path="/users" element={<UsersPage />} />}
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}
