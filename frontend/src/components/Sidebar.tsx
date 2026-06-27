import { Link, useLocation } from "react-router-dom";
import type { CurrentUser } from "../types";
import { useI18n } from "../i18n";
import type { Lang, TransKey } from "../i18n";

type NavItem = { to: string; labelKey: TransKey; icon: string; aliases?: string[] };

const primaryItems: NavItem[] = [
  { to: "/", labelKey: "nav.evaluations", icon: "ti-player-play" },
  { to: "/monitoring", labelKey: "nav.monitoring", icon: "ti-activity" },
  { to: "/datasets", labelKey: "nav.datasets", icon: "ti-database", aliases: ["/upload"] },
  { to: "/targets", labelKey: "nav.endpoints", icon: "ti-target" },
  { to: "/repos", labelKey: "nav.sourceCode", icon: "ti-code" },
  { to: "/new-run", labelKey: "nav.startEvaluation", icon: "ti-circle-plus" },
];

interface SidebarProps {
  currentUser?: CurrentUser | null;
  onLogout?: () => void;
}

function userInitial(username: string): string {
  return username.trim().charAt(0).toUpperCase() || "?";
}

export function Sidebar({ currentUser = null, onLogout }: SidebarProps) {
  const location = useLocation();
  const { t, lang, setLang } = useI18n();

  function userDisplayName(user: CurrentUser): string {
    if (user.id === 0) return t("user.localAccess");
    if (user.is_admin) return t("user.adminUser");
    return user.username.charAt(0).toUpperCase() + user.username.slice(1);
  }

  const secondaryItems: NavItem[] = [
    { to: "/settings", labelKey: "nav.settings", icon: "ti-settings" },
    ...(currentUser?.is_admin ? [{ to: "/users", labelKey: "nav.users" as TransKey, icon: "ti-users" }] : []),
  ];

  const renderLink = ({ to, labelKey, icon, aliases = [] }: NavItem) => {
    const active = location.pathname === to || aliases.includes(location.pathname);
    return (
      <Link
        key={to}
        to={to}
        aria-current={active ? "page" : undefined}
        className={`nav-link${active ? " active" : ""}`}
      >
        <i className={`ti ${icon}`} aria-hidden="true" />
        {t(labelKey)}
      </Link>
    );
  };

  return (
    <aside className="sidebar">
      <div className="brand" style={{ display: "flex", alignItems: "center" }}>
        <div className="brand-logo">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
            <path d="M12 3c0 4.97-4.03 9-9 9 4.97 0 9 4.03 9 9 0-4.97 4.03-9 9-9-4.97 0-9-4.03-9-9z"/>
          </svg>
        </div>
        <div className="brand-copy">
          <span className="brand-title">EvalEngine</span>
          <span className="brand-subtitle">{t("brand.subtitle")}</span>
        </div>
      </div>

      <nav className="nav-section" aria-label="Primary navigation">
        {primaryItems.map(renderLink)}
      </nav>

      <div className="sidebar-spacer" aria-hidden="true" />

      <nav className="sidebar-bottom" aria-label="Settings navigation">
        <div className="lang-switcher">
          <i className="ti ti-language" aria-hidden="true" />
          <span>{lang === "en" ? "English" : "中文"}</span>
          <select
            className="lang-select"
            aria-label={t("lang.label")}
            value={lang}
            onChange={(e) => setLang(e.target.value as Lang)}
          >
            <option value="en">English</option>
            <option value="zh">中文</option>
          </select>
          <i className="ti ti-chevron-down" style={{ marginLeft: "auto", fontSize: 14, width: "auto" }} aria-hidden="true" />
        </div>
        {secondaryItems.map(renderLink)}
        {currentUser && (
          <div className="user-card">
            <div className="avatar" aria-hidden="true">{userInitial(currentUser.username)}</div>
            <div className="user-meta">
              <div className="user-name">{userDisplayName(currentUser)}</div>
              <div className="user-plan">{currentUser.id === 0 ? t("user.localMode") : currentUser.username}</div>
            </div>
            {onLogout && (
              <button type="button" className="user-logout" onClick={onLogout} aria-label={t("nav.signOut")}>
                <i className="ti ti-logout" aria-hidden="true" />
              </button>
            )}
          </div>
        )}
      </nav>
    </aside>
  );
}
