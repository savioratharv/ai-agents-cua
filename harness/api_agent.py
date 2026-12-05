"""A hosted model as a whole agent ("X alone"), through an OpenAI-compatible API (`--agent api --api-model ...`).

It is Holo's agent with only the endpoint changed: the same system prompt, tools (0-1000 coordinates, `answer`,
`infeasible`), screenshot window (step-0 screenshot plus the latest five) and history handling, so its score is
comparable with Holo alone. Per model (harness.llm.API_MODELS): sampling, the screenshot size sent, and list prices,
from which each call's cost is logged and the attempt's total kept in `agent.usd`.
"""

from __future__ import annotations

import os

from harness.holo_agent import HoloAgent
from harness.llm import API_MODELS, CallLog, make_client


def make_api_agent(name: str, log: CallLog, client=None) -> HoloAgent:
    spec = API_MODELS[name]
    if client is None:
        key = os.environ.get(spec["key_env"])
        if not key:
            raise RuntimeError(f"--api-model {name} needs {spec['key_env']} in the environment")
        client = make_client(spec["base_url"], api_key=key)
    sampling = dict(spec["sampling"])
    agent = HoloAgent(client, log, model=spec["model"], temperature=sampling.pop("temperature"),
                      chat_options={"vllm": False, "price": spec["price"], "extra_body": dict(spec.get("extra_body") or {}),
                                    **sampling},
                      image_size=spec.get("image_size"), pixel_coords=spec.get("pixel_coords", False))
    return agent
