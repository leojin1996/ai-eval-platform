import React from "react";
import { useI18n } from "../i18n";
import type { TransKey } from "../i18n";

export function PageTopbar({
  title,
}: {
  title: string;
}) {
  return (
    <header className="page-topbar">
      <div className="topbar-title-row">
        <h1 className="topbar-title">{title}</h1>
      </div>
    </header>
  );
}

const STATUS_MAP: Record<string, ["ok" | "err" | "run" | "pending" | "dim", string, TransKey]> = {
  active: ["ok", "ti-point-filled", "status.active"],
  completed: ["ok", "ti-check", "status.completed"],
  done: ["ok", "ti-check", "status.completed"],
  failed: ["err", "ti-alert-circle", "status.failed"],
  cancelled: ["dim", "ti-ban", "status.cancelled"],
  cloning: ["run", "ti-refresh", "status.cloning"],
  pending: ["pending", "ti-clock", "status.pending"],
  running: ["run", "ti-point-filled", "status.running"],
  ready: ["ok", "ti-point-filled", "status.active"],
};

export function StatusPill({ status, label }: { status: string; label?: string }) {
  const { t } = useI18n();
  const mapped = STATUS_MAP[status];
  const tone = mapped ? mapped[0] : "dim";
  const icon = mapped ? mapped[1] : "ti-point";
  const defaultLabel = mapped ? t(mapped[2]) : status;
  return (
    <span className={`pill tone-${tone}`}>
      <i className={`ti ${icon}`} aria-hidden="true" />
      {label ?? defaultLabel}
    </span>
  );
}

export function PassRateBar({ rate }: { rate: number | null | undefined }) {
  if (rate == null) {
    return <span className="mono" style={{ color: "var(--text-dim)" }}>--</span>;
  }
  const pct = Math.round(rate * 100);
  const tone = pct >= 80 ? "ok" : pct >= 50 ? "pending" : "err";
  return (
    <span className="passbar">
      <span className="passbar-track">
        <span className={`passbar-fill fill-${tone}`} style={{ width: `${pct}%` }} />
      </span>
      <span className="mono" style={{ color: `var(--${tone})` }}>{pct}%</span>
    </span>
  );
}

export function MetricCard({
  label,
  value,
  icon,
}: {
  label: string;
  value: React.ReactNode;
  icon?: string;
}) {
  return (
    <div className="metric">
      <div className="metric-heading">
        {icon && (
          <span className="metric-icon">
            <i className={`ti ${icon}`} aria-hidden="true" />
          </span>
        )}
        <p className="metric-label">{label}</p>
      </div>
      <p className="metric-value mono">{value}</p>
    </div>
  );
}

type ButtonVariant = "primary" | "secondary";

export function Button({
  children,
  variant = "primary",
  onClick,
  type = "button",
  disabled,
  className = "",
  ariaLabel,
}: {
  children: React.ReactNode;
  variant?: ButtonVariant;
  onClick?: () => void;
  type?: "button" | "submit" | "reset";
  disabled?: boolean;
  className?: string;
  ariaLabel?: string;
}) {
  return (
    <button
      className={`button ${variant}${className ? ` ${className}` : ""}`}
      type={type}
      onClick={onClick}
      disabled={disabled}
      aria-label={ariaLabel}
    >
      {children}
    </button>
  );
}

export function Card({
  children,
  className = "",
  style,
}: {
  children: React.ReactNode;
  className?: string;
  style?: React.CSSProperties;
}) {
  return <div className={`card${className ? ` ${className}` : ""}`} style={style}>{children}</div>;
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  const id = React.useId();
  const child = React.isValidElement<{ id?: string }>(children)
    ? React.cloneElement(children, { id })
    : children;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {child}
      {hint && <span className="field-hint">{hint}</span>}
    </div>
  );
}

export function Select({
  value,
  onChange,
  children,
  placeholder,
  id,
}: {
  value: string;
  onChange: (v: string) => void;
  children: React.ReactNode;
  placeholder?: string;
  id?: string;
}) {
  return (
    <select className="select" id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      {placeholder && (
        <option value="" disabled>
          {placeholder}
        </option>
      )}
      {children}
    </select>
  );
}

type BadgeTone = "ok" | "err" | "run" | "pending" | "dim" | "accent";

export function Badge({
  tone,
  children,
}: {
  tone: BadgeTone;
  children: React.ReactNode;
}) {
  return <span className={`badge tone-${tone}`}>{children}</span>;
}

export function Dropzone({ onFile }: { onFile: (f: File) => void }) {
  const inputRef = React.useRef<HTMLInputElement>(null);
  const { t } = useI18n();

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    const file = e.dataTransfer.files[0];
    if (file) onFile(file);
  }

  function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) onFile(file);
  }

  return (
    <div
      className="dropzone"
      onDragOver={(e) => e.preventDefault()}
      onDrop={handleDrop}
      onClick={() => inputRef.current?.click()}
    >
      <span className="dropzone-icon">
        <i className="ti ti-file-upload" aria-hidden="true" />
      </span>
      <div className="dropzone-title">{t("dropzone.title")}</div>
      <div className="dropzone-meta">{t("dropzone.formats")}</div>
      <span className="dropzone-action">{t("dropzone.browse")}</span>
      <input
        ref={inputRef}
        type="file"
        accept=".csv,.json,.xlsx"
        style={{ display: "none" }}
        onChange={handleChange}
      />
    </div>
  );
}

export function ListCard({
  name,
  meta,
  icon = "ti-braces",
  side,
  onDelete,
  children,
}: {
  name: string;
  meta?: string;
  icon?: string;
  side?: React.ReactNode;
  onDelete?: () => void;
  children?: React.ReactNode;
}) {
  const { t } = useI18n();
  return (
    <div className="list-card">
      <span className="list-icon">
        <i className={`ti ${icon}`} aria-hidden="true" />
      </span>
      <div className="list-card-content">
        <div className="list-name">{name}</div>
        {meta && <div className="list-meta">{meta}</div>}
        {children}
      </div>
      {side != null ? (
        <div className="list-card-side">{side}</div>
      ) : onDelete ? (
        <button type="button" className="button secondary" onClick={onDelete} aria-label={t("common.delete")}>
          <i className="ti ti-trash" aria-hidden="true" />
        </button>
      ) : null}
    </div>
  );
}

export function Modal({
  title,
  onClose,
  children,
  width = 600,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  width?: number | string;
}) {
  const { t } = useI18n();
  return (
    <div className="modal-backdrop" onClick={onClose} style={{
      position: "fixed", inset: 0, zIndex: 100, display: "flex", alignItems: "center", justifyContent: "center", background: "rgba(0,0,0,0.6)", padding: 20
    }}>
      <div className="modal-content panel" onClick={e => e.stopPropagation()} style={{
        width, maxWidth: "100%", maxHeight: "100%", display: "flex", flexDirection: "column", background: "var(--bg-main)"
      }}>
        <div className="panel-header">
          <h2 className="panel-title">{title}</h2>
          <button type="button" className="button secondary" onClick={onClose} style={{ padding: "0 10px" }} aria-label={t("common.close")}>
            <i className="ti ti-x" aria-hidden="true" />
          </button>
        </div>
        <div className="panel-body" style={{ overflowY: "auto", flex: 1, padding: 0 }}>
          {children}
        </div>
      </div>
    </div>
  );
}
