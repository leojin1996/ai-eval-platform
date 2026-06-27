from app.schemas import LogSource, Evidence, Diagnosis, CaseEvidence

def test_logsource_defaults_to_none():
    assert LogSource().type == "none"

def test_diagnosis_holds_evidence():
    d = Diagnosis(root_cause="x", evidence=[Evidence(kind="code", ref="a.py:1")],
                  suggested_fix="y", confidence=0.8)
    assert d.evidence[0].kind == "code" and d.confidence == 0.8
