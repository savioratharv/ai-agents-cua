"""Model calls to the vLLM server, with the same output limits for every model.

Both models get: thinking on, at most THINKING_BUDGET reasoning tokens (vLLM's thinking_token_budget,
which forces </think> when the budget runs out), and at most MAX_NEW_TOKENS new tokens per step.
The server runs with --reasoning-parser qwen3, so reasoning arrives separately from the content.

chat(..., vllm=False, price=...) is for hosted OpenAI-compatible APIs (API_MODELS, `--agent api`): no vLLM
parameters, and each call's cost is logged and added to the run-wide API_SPEND.
"""

from __future__ import annotations

import os
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any

import openai

THINKING_BUDGET = 1024
MAX_NEW_TOKENS = 1536
RETRYABLE = (openai.APIConnectionError, openai.APITimeoutError, openai.RateLimitError, openai.InternalServerError)

# Hosted models for `--agent api`: an OpenAI-compatible endpoint, the env var holding its key, list prices per
# token, sampling, and the screenshot size sent (actions still map to the full screen).
API_MODELS = {
    "kimi-k3.1-pro": {
        "base_url": "https://api.fireworks.ai/inference/v1",
        "model": "accounts/fireworks/models/kimi-k3p1-pro",
        "key_env": "FIREWORKS_KEY",
        # Fireworks serverless, from the model page on 2026-11-25: $2.00 / $0.20 cached / $10.00 per 1M tokens.
        "price": {"input": 2.0e-6, "cached": 0.2e-6, "output": 10.0e-6},
        # The provider's default sampling (the model page recommends none); room for reasoning before the call.
        "sampling": {"temperature": None, "max_tokens": 8192},
        "extra_body": {},
        # A grounding probe on 12 clicks Holo got right: median miss 6 px with pixel coordinates on 1280x720
        # screenshots (9 px with 0-1000), 7 of 12 within 30 px. A 1280x720 screenshot is ~1,300 tokens.
        "image_size": (1280, 720),
        # Pixel coordinates: in g4-kimi, asked for 0-1000, Kimi answered in image pixels about half the time
        # (13 of 28 menu-bar clicks), so those clicks landed in the wrong place.
        "pixel_coords": True,
    },
}
API_SPEND = {"usd": 0.0, "calls": 0}  # run-wide, shared across worker threads
_api_lock = threading.Lock()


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


def chat(client: openai.OpenAI, log: CallLog, *, retries: int = 8, vllm: bool = True, price: dict | None = None,
         **request: Any):
    """chat.completions.create with retries on transient errors and a usage record per call.
    vllm=True adds our vLLM limits (thinking budget, MAX_NEW_TOKENS); price ({"input", "cached", "output"} USD per
    token) adds the call's cost to its record and to API_SPEND."""
    extra = dict(request.pop("extra_body", None) or {})
    if vllm:
        extra.setdefault("thinking_token_budget", THINKING_BUDGET)
        kwargs = extra.setdefault("chat_template_kwargs", {})
        kwargs.setdefault("enable_thinking", True)
        request.setdefault("max_tokens", MAX_NEW_TOKENS)
    last: Exception | None = None
    for attempt in range(retries + 1):
        t0 = time.time()
        try:
            resp = client.chat.completions.create(extra_body=extra or None, **request)
        except (*RETRYABLE, openai.APIStatusError) as error:
            # 408 is Modal's request timeout under load: the server is fine, so retry it like a dropped connection.
            # Eight retries back off for about 5 minutes in total: in full-holo60 the server stopped answering for
            # about 2.5 minutes, longer than the earlier four retries (about 75 s), and every slot voided at once.
            if isinstance(error, openai.APIStatusError) and not isinstance(error, RETRYABLE) and error.status_code != 408:
                raise
            last = error
            time.sleep(min(5 * 2 ** attempt, 60) * (0.5 + random.random()))
            continue
        usage = resp.usage
        details = getattr(usage, "prompt_tokens_details", None)
        record = {
            "latency_s": round(time.time() - t0, 3),
            "prompt_tokens": getattr(usage, "prompt_tokens", None),
            "completion_tokens": getattr(usage, "completion_tokens", None),
            "cached_tokens": getattr(details, "cached_tokens", None) if details else None,
            "finish_reason": resp.choices[0].finish_reason,
            "attempt": attempt,
        }
        if price:
            prompt, cached = record["prompt_tokens"] or 0, record["cached_tokens"] or 0
            cost = ((prompt - cached) * price["input"] + cached * price["cached"]
                    + (record["completion_tokens"] or 0) * price["output"])
            record["cost_usd"] = round(cost, 7)
            with _api_lock:
                API_SPEND["usd"] += cost
                API_SPEND["calls"] += 1
        log.calls.append(record)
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
