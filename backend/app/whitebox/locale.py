from __future__ import annotations

from typing import Literal

AnalysisLocale = Literal["en", "zh"]


def normalize_analysis_locale(value: str | None) -> AnalysisLocale:
    return "zh" if value == "zh" else "en"


def resolve_analysis_locale(*, explicit: str | None = None, config_snapshot: dict | None = None) -> AnalysisLocale:
    if explicit in ("en", "zh"):
        return explicit
    analysis = (config_snapshot or {}).get("analysis") or {}
    locale = analysis.get("locale")
    return normalize_analysis_locale(locale if isinstance(locale, str) else None)


def analysis_language_rule(locale: AnalysisLocale) -> str:
    if locale == "zh":
        return (
            "请用简体中文撰写 root_cause、evidence 里的 note、suggested_fix，"
            "以及汇总阶段的 summary 和 fixes[].title。"
        )
    return (
        "Write root_cause, evidence notes, suggested_fix, summary, and fixes[].title in English."
    )
