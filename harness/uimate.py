"""UI-Mate-9B in its own published agent (UIMateAgent @ 1cb9e1e, vendored unmodified in third_party/ui_mate),
configured like the earlier "native" arm:

- reference prompt (l2), relative coordinates, thinking on and kept in history, no observation text;
- images_to_keep=5 with keep_first_image=True: the step-0 screenshot plus the latest five (6 in all, as
  confirmed for the earlier runs), older ones collapsed to the agent's placeholder text;
- temperature 1.0, top_p 0.95, seeded per episode and turn;
- thinking cut at 1,024 tokens and at most 1,536 new tokens per step (harness.llm).
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

from harness.llm import CallLog, SeededClient

VENDOR = Path(__file__).resolve().parents[1] / "third_party" / "ui_mate"

NATIVE_CONFIG = dict(
    prompt_type="l2",
    history_n=200,
    coordinate_type="relative",
    api_backend="openai",
    enable_thinking=True,
    include_observation_in_history=False,
    include_thinking_in_history=True,
    recent_think_steps=None,
    images_to_keep=5,
    keep_first_image=True,
    temperature=1.0,
    top_p=0.95,
    max_tokens=1536,
)


def _register_bare_packages() -> None:
    """Make `core`, `mm_agents` and `workflow` importable without running UI-Mate's package __init__ files,
    which pull in its runner stack and its own fork of desktop_env (it would clash with OSWorld's)."""
    for name in ("core", "mm_agents", "workflow"):
        if name in sys.modules:
            continue
        pkg = types.ModuleType(name)
        pkg.__path__ = [str(VENDOR / name)]
        sys.modules[name] = pkg


def make_uimate_agent(client, log: CallLog, model: str = "UI_Mate"):
    _register_bare_packages()
    from mm_agents.ui_mate import UIMateAgent  # noqa: E402  (vendored, unmodified)

    transport = SeededClient(client=client, log=log)
    agent = UIMateAgent(model=model, llm_client=transport, **NATIVE_CONFIG)
    agent.transport = transport  # the runner sets transport.seed / turn per episode
    return agent
