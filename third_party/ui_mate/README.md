# Vendored UI-Mate agent code

Copied unmodified from github.com/Tencent/UI-Mate at commit `1cb9e1e` (2026-08-31), `osworker_bench/`:
- `mm_agents/ui_mate.py` (UIMateAgent), `mm_agents/utils/vision_utils.py`
- `core/llm/` (LLMClient protocol and the OpenAI transport)
- `workflow/consume.py`

Only these files are copied. The upstream package `__init__.py` files for `core`, `workflow` and `mm_agents`
import UI-Mate's runner stack and its fork of `desktop_env`, which clashes with OSWorld's. `harness/uimate.py`
registers bare package modules instead, so the agent file itself runs exactly as published. License: `LICENSE`.
