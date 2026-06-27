import type { ReactNode } from "react";
import { Sidebar } from "./Sidebar";
import type { CurrentUser } from "../types";

interface LayoutProps {
  children: ReactNode;
  currentUser?: CurrentUser | null;
  onLogout?: () => void;
}

export function Layout({ children, currentUser = null, onLogout }: LayoutProps) {
  return (
    <div className="app-root">
      <Sidebar currentUser={currentUser} onLogout={onLogout} />
      <main className="main-shell">{children}</main>
    </div>
  );
}
