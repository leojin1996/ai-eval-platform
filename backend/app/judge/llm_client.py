from __future__ import annotations
import os
import litellm
from app.schemas import JudgeConfig

# Drop params a given provider doesn't support (e.g. response_format on some
# models) instead of raising — keeps the judge truly provider-agnostic.
litellm.drop_params = True


def _completion(kwargs: dict):
    """Call litellm; if the model rejects the temperature *value* (some reasoning
    models, e.g. GPT-5.x, only allow the default 1), retry once without it.
    drop_params handles unsupported params but not unsupported values."""
    try:
        return litellm.completion(**kwargs)
    except Exception as e:  # noqa: BLE001 — provider-agnostic value rejection
        if "temperature" in kwargs and "temperature" in str(e).lower():
            retry = {k: v for k, v in kwargs.items() if k != "temperature"}
            return litellm.completion(**retry)
        raise


def complete(config: JudgeConfig, system: str, user: str, json_mode: bool = True) -> str:
    kwargs: dict = {
        "model": config.provider_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": config.temperature,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    if config.api_key_env:
        kwargs["api_key"] = os.environ.get(config.api_key_env)
    if config.api_base:
        kwargs["api_base"] = config.api_base
    resp = _completion(kwargs)
    return resp.choices[0].message.content


def complete_with_tools(config: JudgeConfig, messages: list[dict], tools: list[dict],
                        tool_choice: str = "auto") -> dict:
    kwargs: dict = {"model": config.provider_model, "messages": messages,
                    "tools": tools, "tool_choice": tool_choice, "temperature": config.temperature}
    if config.api_key_env:
        kwargs["api_key"] = os.environ.get(config.api_key_env)
    if config.api_base:
        kwargs["api_base"] = config.api_base
    msg = _completion(kwargs).choices[0].message
    calls = [{"id": getattr(tc, "id", ""), "name": tc.function.name,
              "arguments": tc.function.arguments} for tc in (getattr(msg, "tool_calls", None) or [])]
    return {"content": getattr(msg, "content", None), "tool_calls": calls}
