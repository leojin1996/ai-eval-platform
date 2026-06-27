from app.schemas import EvalCase, Turn, TargetConfig, AuthConfig
from app.adapter.target_adapter import build_request, extract

SAMPLE_TARGET = TargetConfig(
    name="my-app",
    base_url="https://svc.example.com",
    endpoint_path="/api/v1/chat",
    method="POST",
    auth=AuthConfig(type="bearer", header_name="Authorization", token_env="TARGET_BEARER_TOKEN"),
    request_template={"message": "{{turns[-1].content}}", "region": "{{metadata.region}}"},
    response_extractor={"answer": "$.answer", "extra": {"should_escalate": "$.should_escalate"}},
)


def test_build_request_renders_template_and_auth():
    case = EvalCase(external_id="1", turns=[Turn(content="Where is order 5?")], metadata={"region": "AU"})
    spec = build_request(case, SAMPLE_TARGET, token="secret-tok")
    assert spec.url == "https://svc.example.com/api/v1/chat"
    assert spec.method == "POST"
    assert spec.json_body == {"message": "Where is order 5?", "region": "AU"}
    assert spec.headers["Authorization"] == "Bearer secret-tok"


def test_build_request_missing_metadata_renders_empty():
    case = EvalCase(external_id="1", turns=[Turn(content="hi")], metadata={})
    spec = build_request(case, SAMPLE_TARGET, token=None)
    assert spec.json_body["region"] == ""
    assert "Authorization" not in spec.headers


def test_extract_answer_and_extra():
    out = extract({"answer": "It shipped.", "should_escalate": True}, SAMPLE_TARGET)
    assert out["answer"] == "It shipped."
    assert out["extra"]["should_escalate"] is True


def test_extracts_target_usage_from_default_usage_shape():
    out = extract({
        "answer": "It shipped.",
        "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20, "llm_calls": 2},
    }, SAMPLE_TARGET)
    assert out["usage"] == {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20, "llm_calls": 2}


def test_extract_missing_path_returns_none():
    out = extract({"foo": "bar"}, SAMPLE_TARGET)
    assert out["answer"] is None
