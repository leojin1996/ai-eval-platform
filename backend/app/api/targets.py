from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from app.api.deps import get_session
from app.api.schemas_api import TargetDetailOut, TargetOut, TargetUpdate
from app.schemas import TargetConfig
from app.db.models import Run, TargetConfigRow

router = APIRouter()


def _mask_token(token: str | None) -> str | None:
    if not token:
        return None
    if len(token) <= 10:
        return "********"
    return f"{token[:6]}...{token[-4:]}"


def _auth_source(auth: dict | None) -> str:
    auth = auth or {}
    if auth.get("type") == "none":
        return "none"
    if auth.get("token"):
        return "direct"
    if auth.get("token_env"):
        return "env"
    return "none"


def _target_out(row: TargetConfigRow) -> TargetOut:
    auth = row.auth or {}
    return TargetOut(
        id=row.id,
        name=row.name,
        base_url=row.base_url,
        endpoint_path=row.endpoint_path,
        auth_type=auth.get("type", "none"),
        auth_source=_auth_source(auth),
        token_env=auth.get("token_env"),
        token_masked=_mask_token(auth.get("token")),
    )


def _target_detail_out(row: TargetConfigRow) -> TargetDetailOut:
    auth = row.auth or {}
    return TargetDetailOut(
        id=row.id,
        name=row.name,
        base_url=row.base_url,
        endpoint_path=row.endpoint_path,
        auth_type=auth.get("type", "none"),
        auth_source=_auth_source(auth),
        token_env=auth.get("token_env"),
        token_masked=_mask_token(auth.get("token")),
        method=row.method or "POST",
        request_template=row.request_template or {},
        response_extractor=row.response_extractor or {},
    )


@router.post("/targets")
def create_target(cfg: TargetConfig, session=Depends(get_session)):
    row = TargetConfigRow(name=cfg.name, base_url=cfg.base_url, endpoint_path=cfg.endpoint_path,
                          method=cfg.method, auth=cfg.auth.model_dump(),
                          request_template=cfg.request_template, response_extractor=cfg.response_extractor)
    session.add(row); session.commit()
    return _target_out(row)


@router.get("/targets", response_model=list[TargetOut])
def list_targets(session=Depends(get_session)):
    return [
        _target_out(r)
        for r in session.query(TargetConfigRow).order_by(TargetConfigRow.id.desc()).all()
    ]


@router.get("/targets/{target_id}", response_model=TargetDetailOut)
def get_target(target_id: int, session=Depends(get_session)):
    row = session.get(TargetConfigRow, target_id)
    if row is None:
        raise HTTPException(404, "target not found")
    return _target_detail_out(row)


@router.patch("/targets/{target_id}", response_model=TargetOut)
def update_target(target_id: int, patch: TargetUpdate, session=Depends(get_session)):
    row = session.get(TargetConfigRow, target_id)
    if row is None:
        raise HTTPException(404, "target not found")

    updates = patch.model_dump(exclude_unset=True)
    for field in ("name", "base_url", "endpoint_path", "method", "request_template", "response_extractor"):
        if field in updates:
            setattr(row, field, updates[field])

    if "auth" in patch.model_fields_set:
        auth_fields = patch.auth.model_dump(exclude_unset=True) if patch.auth else {}
        existing = dict(row.auth or {})
        if auth_fields.get("type") == "none":
            row.auth = {"type": "none", "header_name": auth_fields.get("header_name", "Authorization"),
                        "token_env": None, "token": None}
        else:
            merged = {**existing, **auth_fields}
            if merged.get("token"):
                merged["token_env"] = None
            elif merged.get("token_env"):
                merged["token"] = None
            row.auth = merged

    session.commit()
    return _target_out(row)


@router.delete("/targets/{target_id}")
def delete_target(target_id: int, session=Depends(get_session)):
    row = session.get(TargetConfigRow, target_id)
    if row is None:
        raise HTTPException(404, "target not found")
    run_count = session.query(Run).filter_by(target_config_id=target_id).count()
    if run_count > 0:
        raise HTTPException(400, detail="Cannot delete target: it is used by one or more runs.")
    session.delete(row)
    session.commit()
    return {"ok": True}
