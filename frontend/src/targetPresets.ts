import type { TransKey } from "./i18n";

export type AuthMode = "none" | "env" | "direct";

export type TargetPreset = {
  id: string;
  labelKey: TransKey;
  descriptionKey: TransKey;
  base_url: string;
  endpoint_path: string;
  method: string;
  authMode: AuthMode;
  tokenEnv: string;
  request_template: Record<string, unknown>;
  response_extractor: Record<string, unknown>;
};

export const DEFAULT_PRESET_ID = "generic-message";

export const TARGET_PRESETS: TargetPreset[] = [
  {
    id: "generic-message",
    labelKey: "targets.presetGeneric",
    descriptionKey: "targets.presetGenericDesc",
    base_url: "http://localhost:8000",
    endpoint_path: "/api/v1/chat",
    method: "POST",
    authMode: "env",
    tokenEnv: "TARGET_BEARER_TOKEN",
    request_template: {
      message: "{{turns[-1].content}}",
      region: "{{metadata.region}}",
    },
    response_extractor: {
      answer: "$.answer",
      extra: { should_escalate: "$.should_escalate" },
    },
  },
  {
    id: "anchenchat-complete",
    labelKey: "targets.presetAnchenChat",
    descriptionKey: "targets.presetAnchenChatDesc",
    base_url: "http://host.docker.internal:8011",
    endpoint_path: "/chat/complete",
    method: "POST",
    authMode: "none",
    tokenEnv: "",
    request_template: {
      device_id: "eval-engine",
      assistant_id: "sales",
      messages: [{ role: "user", content: "{{turns[-1].content}}" }],
    },
    response_extractor: {
      answer: "$.text",
      extra: { route: "$.route" },
    },
  },
  {
    id: "sales-query",
    labelKey: "targets.presetSalesQuery",
    descriptionKey: "targets.presetSalesQueryDesc",
    base_url: "http://host.docker.internal:8011",
    endpoint_path: "/sales/query",
    method: "POST",
    authMode: "none",
    tokenEnv: "",
    request_template: {
      question: "{{turns[-1].content}}",
    },
    response_extractor: {
      answer: "$.answer",
      extra: { route: "$.intent.route" },
    },
  },
];

export function getPreset(id: string): TargetPreset | undefined {
  return TARGET_PRESETS.find((preset) => preset.id === id);
}

export function formatTargetJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

export function parseJsonObject(
  raw: string,
  label: string,
): { ok: true; value: Record<string, unknown> } | { ok: false; error: string } {
  try {
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return { ok: false, error: `${label} must be a JSON object` };
    }
    return { ok: true, value: parsed as Record<string, unknown> };
  } catch {
    return { ok: false, error: `Invalid JSON in ${label}` };
  }
}

export type TargetImportPayload = {
  name?: string;
  base_url?: string;
  endpoint_path?: string;
  method?: string;
  auth?: {
    type?: string;
    header_name?: string;
    token_env?: string | null;
    token?: string | null;
  };
  request_template?: Record<string, unknown>;
  response_extractor?: Record<string, unknown>;
};

export function parseTargetImportJson(
  raw: string,
): { ok: true; value: TargetImportPayload } | { ok: false; error: string } {
  try {
    const parsed = JSON.parse(raw) as TargetImportPayload;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return { ok: false, error: "Import JSON must be an object" };
    }
    return { ok: true, value: parsed };
  } catch {
    return { ok: false, error: "Invalid JSON" };
  }
}

export function authModeFromImport(auth: TargetImportPayload["auth"]): AuthMode {
  if (!auth || auth.type === "none") return "none";
  if (auth.token) return "direct";
  if (auth.token_env) return "env";
  return "none";
}
