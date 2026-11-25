"""Model calls to the vLLM server, with the same output limits for every model.

Both models get: thinking on, at most THINKING_BUDGET reasoning tokens (vLLM's thinking_token_budget,
which forces </think> when the budget runs out), and at most MAX_NEW_TOKENS new tokens per step.
The server runs with --reasoning-parser qwen3, so reasoning arrives separately from the content.
"""

from __future__ import annotations

import os
import random
import time
from dataclasses import dataclass, field
from typing import Any

import openai

THINKING_BUDGET = 1024
MAX_NEW_TOKENS = 1536
RETRYABLE = (openai.APIConnectionError, openai.APITimeoutError, openai.RateLimitError, openai.InternalServerError)


class ModelUnavailable(RuntimeError):
    """The server kept failing; the runner marks the attempt void instead of scoring it."""


def make_client(base_url: str | None = None, api_key: str | None = None, timeout: float = 300.0) -> openai.OpenAI:
    return openai.OpenAI(base_url=base_url or os.environ["VLLM_BASE_URL"],
                         api_key=api_key or os.environ["VLLM_API_KEY"], timeout=timeout, max_retries=0)


def reasoning_of(message: Any) -> str:
    for name in ("reasoning", "reasoning_content"):
        value = getattr(message, name, None)
        if value is None and getattr(message, "model_extra", None):
            value = message.model_extra.get(name)
        if value:
            return value
    return ""


@dataclass
class CallLog:
    """One record per model call, read by the runner after each step."""
    calls: list[dict] = field(default_factory=list)

    def take(self) -> list[dict]:
        out, self.calls = self.calls, []
        return out


def chat(client: openai.OpenAI, log: CallLog, *, retries: int = 4, **request: Any):
    """chat.completions.create with retries on transient errors and a usage record per call."""
    extra = dict(request.pop("extra_body", None) or {})
    extra.setdefault("thinking_token_budget", THINKING_BUDGET)
    kwargs = extra.setdefault("chat_template_kwargs", {})
    kwargs.setdefault("enable_thinking", True)
    request.setdefault("max_tokens", MAX_NEW_TOKENS)
    last: Exception | None = None
    for attempt in range(retries + 1):
        t0 = time.time()
        try:
            resp = client.chat.completions.create(extra_body=extra, **request)
        except (*RETRYABLE, openai.APIStatusError) as error:
            # 408 is Modal's request timeout under load: the server is fine, so retry it like a dropped connection.
            if isinstance(error, openai.APIStatusError) and not isinstance(error, RETRYABLE) and error.status_code != 408:
                raise
            last = error
            time.sleep(min(5 * 2 ** attempt, 60) * (0.5 + random.random()))
            continue
        usage = resp.usage
        details = getattr(usage, "prompt_tokens_details", None)
        log.calls.append({
            "latency_s": round(time.time() - t0, 3),
            "prompt_tokens": getattr(usage, "prompt_tokens", None),
            "completion_tokens": getattr(usage, "completion_tokens", None),
            "cached_tokens": getattr(details, "cached_tokens", None) if details else None,
            "finish_reason": resp.choices[0].finish_reason,
            "attempt": attempt,
        })
        return resp
    raise ModelUnavailable(f"model call failed after {retries + 1} attempts: {last}")


@dataclass
class SeededClient:
    """UI-Mate's LLMClient transport (core.llm.protocol): messages in, GenResult out.

    Rebuilds the raw completion text (reasoning + '</think>' + content), which is what UI-Mate's agent
    expects and keeps in its history, as in the earlier runs where the server returned raw text.
    Seeds each call from (episode seed, turn), like the earlier runs.
    """
    client: openai.OpenAI
    log: CallLog
    seed: int = 0
    turn: int = 0

    def generate(self, messages, params):
        from core.llm.protocol import GenResult  # vendored UI-Mate module, importable after harness.uimate setup
        self.turn += 1
        resp = chat(self.client, self.log, model=params.model, messages=messages,
                    max_tokens=min(params.max_tokens, MAX_NEW_TOKENS), temperature=params.temperature,
                    top_p=params.top_p, seed=self.seed * 1000 + self.turn,
                    extra_body={"chat_template_kwargs": {"enable_thinking": bool(params.enable_thinking)}})
        msg = resp.choices[0].message
        reasoning, content = reasoning_of(msg), msg.content or ""
        text = f"{reasoning}</think>{content}" if reasoning else content
        return GenResult(text, meta={"reasoning_chars": len(reasoning)})
