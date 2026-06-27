from __future__ import annotations
import tempfile
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from app.api.deps import get_session
from app.api.schemas_api import EvalSetOut, CaseOut, ManualEvalSetIn
from app.db.models import EvalSet, EvalCaseRow, Run
from app.ingest.eval_set_parser import parse_eval_set

router = APIRouter()


@router.post("/eval-sets", response_model=EvalSetOut)
def upload_eval_set(
    name: str = Form(...),
    description: str | None = Form(None),
    file: UploadFile = File(...),
    session=Depends(get_session),
):
    suffix = Path(file.filename or "").suffix.lower() or ".csv"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
        tmp.write(file.file.read())
        tmp.flush()
        try:
            cases = parse_eval_set(tmp.name)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    clean_description = description.strip() if description else None
    es = EvalSet(name=name, description=clean_description or None, source_filename=file.filename)
    session.add(es); session.flush()
    for c in cases:
        session.add(EvalCaseRow(
            eval_set_id=es.id, external_id=c.external_id,
            turns=[t.model_dump() for t in c.turns], golden_answer=c.golden_answer,
            dimensions=c.dimensions, case_metadata=c.metadata))
    session.commit()
    return EvalSetOut(id=es.id, name=es.name, description=es.description, case_count=len(cases),
                      created_at=es.created_at.isoformat() if es.created_at else None)


@router.post("/eval-sets/manual", response_model=EvalSetOut)
def create_manual_eval_set(payload: ManualEvalSetIn, session=Depends(get_session)):
    es = EvalSet(name=payload.name, source_filename="manual")
    session.add(es); session.flush()
    for idx, entry in enumerate(payload.entries, start=1):
        session.add(EvalCaseRow(
            eval_set_id=es.id,
            external_id=f"manual-{idx}",
            turns=[{"role": "user", "content": entry.input_prompt}],
            golden_answer=entry.expected_output,
            dimensions=None,
            case_metadata={**entry.metadata, "source": "manual"},
        ))
    session.commit()
    return EvalSetOut(id=es.id, name=es.name, description=es.description, case_count=len(payload.entries),
                      created_at=es.created_at.isoformat() if es.created_at else None)


@router.get("/eval-sets", response_model=list[EvalSetOut])
def list_eval_sets(session=Depends(get_session)):
    out = []
    for es in session.query(EvalSet).order_by(EvalSet.id.desc()).all():
        n = session.query(EvalCaseRow).filter_by(eval_set_id=es.id).count()
        out.append(EvalSetOut(id=es.id, name=es.name, description=es.description, case_count=n,
                              created_at=es.created_at.isoformat() if es.created_at else None))
    return out


@router.get("/eval-sets/{eval_set_id}/cases", response_model=list[CaseOut])
def list_cases(eval_set_id: int, session=Depends(get_session)):
    rows = session.query(EvalCaseRow).filter_by(eval_set_id=eval_set_id).all()
    return [CaseOut(external_id=r.external_id, question=(r.turns[-1]["content"] if r.turns else ""),
                    golden_answer=r.golden_answer, dimensions=r.dimensions,
                    metadata=r.case_metadata or {}) for r in rows]

@router.delete("/eval-sets/{eval_set_id}")
def delete_eval_set(eval_set_id: int, session=Depends(get_session)):
    es = session.query(EvalSet).filter_by(id=eval_set_id).first()
    if not es:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    # Check if used by any run
    run_count = session.query(Run).filter_by(eval_set_id=eval_set_id).count()
    if run_count > 0:
        raise HTTPException(status_code=400, detail="Cannot delete dataset: it is used by one or more runs.")
        
    session.query(EvalCaseRow).filter_by(eval_set_id=eval_set_id).delete()
    session.delete(es)
    session.commit()
    return {"ok": True}
