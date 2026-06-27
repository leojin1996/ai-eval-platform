"""Real end-to-end smoke run. Requires a running HTTP target and credentials.

Env:
  TARGET_BASE_URL      e.g. http://localhost:8000
  TARGET_BEARER_TOKEN  bearer token for the target API
  JUDGE_MODEL          litellm model, e.g. openai/gpt-4o  (or deepseek/deepseek-chat, anthropic/claude-...)
  JUDGE_KEY_ENV        name of the env var holding the judge provider key (e.g. OPENAI_API_KEY)
  DATABASE_URL         optional; defaults to sqlite:///./smoke.db
"""
import asyncio, os
from pathlib import Path
from app.db.session import make_engine, make_session_factory, create_all
from app.ingest.eval_set_parser import parse_eval_set
from app.schemas import TargetConfig, AuthConfig, JudgeConfig
from app.runner.orchestrator import run_evaluation
from app.report.export import to_html, to_markdown


async def main():
    base = os.environ["TARGET_BASE_URL"]
    token_env = os.environ.get("TARGET_TOKEN_ENV", "TARGET_BEARER_TOKEN")
    target = TargetConfig(
        name="my-chat-api",
        base_url=base, endpoint_path="/api/v1/chat", method="POST",
        auth=AuthConfig(type="bearer", header_name="Authorization", token_env=token_env),
        request_template={"message": "{{turns[-1].content}}", "region": "{{metadata.region}}"},
        response_extractor={"answer": "$.answer", "extra": {"should_escalate": "$.should_escalate"}},
    )
    judge = JudgeConfig(provider_model=os.environ["JUDGE_MODEL"],
                        api_key_env=os.environ.get("JUDGE_KEY_ENV"))
    cases = parse_eval_set(Path(__file__).parent / "sample_eval.csv")

    engine = make_engine(os.environ.get("DATABASE_URL", "sqlite:///./smoke.db"))
    create_all(engine)
    session = make_session_factory(engine)()

    report = await run_evaluation(cases, target, judge, session=session,
                                  target_token=os.environ[token_env], concurrency=2)
    Path("smoke_report.html").write_text(to_html(report), encoding="utf-8")
    print(to_markdown(report))
    print(f"\nrun_id={report.run_id} pass_rate={report.summary['pass_rate']} -> smoke_report.html")


if __name__ == "__main__":
    asyncio.run(main())
