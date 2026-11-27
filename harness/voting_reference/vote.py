"""Self-consistency voting over sampled Holo replies (HoloAgent(vote=n), router arm plan_stall_vote; scripts/vote_pilot.py).

Holo samples at temperature 0.8, so one reply sometimes slips: a click a little off target, a different button,
a premature `answer`. Voting samples n replies to the same prompt and keeps the one most others agree with.

Two replies agree when their calls match one for one:
  click / double_click / right_click  same kind, coordinates within RADIUS on Holo's 0-1000 grid (about 3%)
  drag                                 both ends within RADIUS
  scroll                               same direction, position within 2 * RADIUS
  type                                 same text (case and surrounding spaces ignored), same press_enter
  hotkey                               same keys
  answer / infeasible / wait           same name
  anything else                        identical arguments
The largest group wins; ties go to the lowest sample index, so sample 0 (the seed's own sample) is kept unless a
strictly larger group disagrees with it. Within the winning group the medoid is kept, so the executed call is
one Holo actually wrote.
"""

from __future__ import annotations

import json
import math
from typing import Any

from harness.voting_reference.holo_agent import HoloAgent, _key

CLICKS = {"click", "double_click", "right_click"}
RADIUS = 30


def _num(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _xy(args: dict, kx: str = "x", ky: str = "y") -> tuple[float, float] | None:
    args = HoloAgent._fix_coords(dict(args))
    x, y = _num(args.get(kx)), _num(args.get(ky))
    return None if x is None or y is None else (x, y)


def _dist(a, b) -> float:
    return math.inf if a is None or b is None else math.hypot(a[0] - b[0], a[1] - b[1])


def _keys(args: dict) -> list[str]:
    keys = args.get("keys") or []
    if isinstance(keys, str):
        keys = keys.replace("+", " ").split()
    return [_key(k) for k in keys if str(k).strip()]


def parse_message(message) -> list[dict]:
    """A chat reply's tool calls as [{"name", "args"}]; calls whose arguments aren't JSON are left out."""
    out = []
    for c in getattr(message, "tool_calls", None) or []:
        try:
            out.append({"name": c.function.name, "args": json.loads(c.function.arguments or "{}")})
        except (ValueError, TypeError):
            pass
    return out


def same_call(a: dict, b: dict) -> bool:
    """a, b: {"name": ..., "args": {...}} as HoloAgent parses them."""
    na, nb, aa, ab = a.get("name"), b.get("name"), a.get("args") or {}, b.get("args") or {}
    if na != nb:
        return False
    if na in CLICKS:
        return _dist(_xy(aa), _xy(ab)) <= RADIUS
    if na == "drag":
        return _dist(_xy(aa), _xy(ab)) <= RADIUS and _dist(_xy(aa, "to_x", "to_y"), _xy(ab, "to_x", "to_y")) <= RADIUS
    if na == "scroll":
        return (str(aa.get("direction", "down")).lower() == str(ab.get("direction", "down")).lower()
                and _dist(_xy(aa), _xy(ab)) <= 2 * RADIUS)
    if na == "type":
        return (str(aa.get("text", "")).strip().lower() == str(ab.get("text", "")).strip().lower()
                and bool(aa.get("press_enter")) == bool(ab.get("press_enter")))
    if na == "hotkey":
        return _keys(aa) == _keys(ab)
    if na in ("answer", "infeasible", "wait"):
        return True
    return aa == ab


def same_reply(a: list[dict], b: list[dict]) -> bool:
    """Two replies (lists of parsed calls) agree when their calls match one for one."""
    return bool(a) and len(a) == len(b) and all(same_call(x, y) for x, y in zip(a, b))


def vote(replies: list[list[dict]]) -> tuple[int, int]:
    """(index of the reply to keep, size of its group). Replies with no valid call never win against valid ones."""
    best, best_group = 0, []
    for i, r in enumerate(replies):
        group = [j for j, s in enumerate(replies) if same_reply(r, s)]
        if len(group) > len(best_group):
            best, best_group = i, group
    if not best_group:  # no reply has a valid call: keep sample 0, as without voting
        return 0, 0
    if 0 in best_group:
        return 0, len(best_group)

    def spread(j: int) -> float:
        first = replies[j][0]
        xy = _xy(first.get("args") or {}) if first.get("name") in CLICKS | {"scroll", "drag"} else None
        return sum(_dist(xy, _xy(replies[k][0].get("args") or {})) for k in best_group) if xy else j

    return min(best_group, key=spread), len(best_group)
