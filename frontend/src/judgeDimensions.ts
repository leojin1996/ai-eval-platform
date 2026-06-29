import type { Lang, TransKey } from "./i18n";

const DIMENSION_KEYS: Record<string, TransKey> = {
  correctness: "dim.correctness",
  relevance: "dim.relevance",
  faithfulness: "dim.faithfulness",
  completeness: "dim.completeness",
  safety: "dim.safety",
  tone: "dim.tone",
};

type TFn = (key: TransKey, params?: Record<string, string | number>) => string;

export function dimensionLabel(dimension: string, t: TFn): string {
  const key = DIMENSION_KEYS[dimension];
  return key ? t(key) : dimension;
}

export function mergeJudgeInstructions(lang: Lang, custom: string): string {
  const langRule = lang === "zh"
    ? "请用简体中文撰写所有 rationale 和 overall_rationale。"
    : "Write all rationale and overall_rationale in English.";
  const trimmed = custom.trim();
  return trimmed ? `${langRule}\n\n${trimmed}` : langRule;
}

export function mergeAnalysisInstructions(lang: Lang, custom: string): string {
  const langRule = lang === "zh"
    ? "请用简体中文撰写 root_cause、evidence 中的 note、suggested_fix、summary 以及 fixes 中的 title。"
    : "Write root_cause, evidence notes, suggested_fix, summary, and fix titles in English.";
  const trimmed = custom.trim();
  return trimmed ? `${langRule}\n\n${trimmed}` : langRule;
}
