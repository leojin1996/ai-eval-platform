from __future__ import annotations
from fastapi import APIRouter, Depends
from app.api.deps import get_session
from app.runtime_config import get_runtime_config
from app.judge.model_catalog import list_models

router = APIRouter()


@router.get("/models")
def get_models(session=Depends(get_session)):
    """Models selectable for the judge / analysis steps.

    ``models`` is the catalog reported by the configured API key (empty if it
    can't be reached); the configured defaults are always included so the UI
    dropdowns are never empty.
    """
    cfg = get_runtime_config(session)
    default_judge = cfg.judge_llm_model
    default_analysis = cfg.analyze_llm_model
    available = list_models()
    merged = list(dict.fromkeys([default_judge, default_analysis, *available]))
    return {
        "default_judge_model": default_judge,
        "default_analysis_model": default_analysis,
        "models": merged,
    }
