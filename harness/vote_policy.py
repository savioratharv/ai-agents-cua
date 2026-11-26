"""Conservative, experimental agreement policies; original vote.py stays unchanged.

Pure helpers over sampled tool calls. They do not execute, block actions, invoke a
model, or verify UI truth. Textual target descriptions and completion evidence
are model reports. Exact normalized labels deliberately under-group paraphrases;
shared hallucinations can still agree. At most nine replies keep exact clique
search small. Candidate quality and benchmark gains need live measurement.
"""
from dataclasses import dataclass
from itertools import combinations
import math
import re

from harness.holo_agent import HoloAgent, _key

RADIUS = 30
CLICKS = {'click', 'double_click', 'right_click'}
MODIFIERS = {'ctrl', 'alt', 'shift', 'win'}


def _text(value):
    return ' '.join(value.casefold().split()) if isinstance(value, str) else ''


def _target(args):
    # Preserve digits, left/right, control type and dialog identity; tolerate only
    # word order, punctuation and articles/prepositions, not synonym guessing.
    words = re.findall(r'[\w]+', _text(args.get('element')))
    return tuple(sorted(w for w in words if w not in {'a', 'an', 'the', 'in', 'on', 'at', 'of'}))


def _xy(args, x='x', y='y'):
    try:
        args = HoloAgent._fix_coords(dict(args))
        point = (float(args[x]), float(args[y]))
        return point if all(math.isfinite(v) and 0 <= v <= 1000 for v in point) else None
    except (ValueError, TypeError, KeyError):
        return None


def _near(a, b, radius=RADIUS):
    return a is not None and b is not None and math.dist(a, b) <= radius


def _keys(value):
    if isinstance(value, str):
        value = value.replace('+', ' ').split()
    if not isinstance(value, (list, tuple)):
        return ()
    keys = [_key(k) for k in value if isinstance(k, str) and k.strip()]
    return tuple(sorted(k for k in keys if k in MODIFIERS) + [k for k in keys if k not in MODIFIERS])


def _completion(args, name):
    report = args.get('progress')
    if not isinstance(report, dict) or report.get('status') != 'MET':
        return None
    evidence = _text(report.get('evidence'))
    content = args.get('content' if name == 'answer' else 'reason')
    # Do not fold the report itself: output paths and answer case may matter.
    return (content, evidence) if isinstance(content, str) and content.strip() and evidence else None


def same_call(a, b):
    if not isinstance(a, dict) or not isinstance(b, dict):
        return False
    name = a.get('name')
    aa, ab = a.get('args'), b.get('args')
    if name != b.get('name') or not isinstance(aa, dict) or not isinstance(ab, dict):
        return False
    if _keys(aa.get('hold', [])) != _keys(ab.get('hold', [])):
        return False
    if name in CLICKS | {'drag', 'scroll'}:
        target = _target(aa)
        if not target or target != _target(ab):
            return False
        if not _near(_xy(aa), _xy(ab), 2 * RADIUS if name == 'scroll' else RADIUS):
            return False
        if name == 'drag':
            return _near(_xy(aa, 'to_x', 'to_y'), _xy(ab, 'to_x', 'to_y'))
        if name == 'scroll':
            return (_text(aa.get('direction')) in {'up', 'down', 'left', 'right'} and
                    _text(aa.get('direction')) == _text(ab.get('direction')) and
                    aa.get('amount', 3) == ab.get('amount', 3))
        return True
    if name == 'type':
        return (isinstance(aa.get('text'), str) and aa['text'] == ab.get('text') and
                aa.get('press_enter', False) == ab.get('press_enter', False))
    if name == 'hotkey':
        keys = _keys(aa.get('keys'))
        return bool(keys) and keys == _keys(ab.get('keys'))
    if name in {'answer', 'infeasible'}:
        completion = _completion(aa, name)
        return completion is not None and completion == _completion(ab, name)
    if name == 'wait':
        return aa.get('seconds', 1) == ab.get('seconds', 1)
    return False  # Unknown tools are not supported agreement evidence.


def same_reply(a, b):
    return (isinstance(a, list) and isinstance(b, list) and bool(a) and len(a) == len(b)
            and all(same_call(x, y) for x, y in zip(a, b)))


def _largest_group(indices, replies):
    for size in range(len(indices), 0, -1):
        for group in combinations(indices, size):
            if all(same_reply(replies[i], replies[j]) for i, j in combinations(group, 2)):
                return group
    return ()


@dataclass(frozen=True)
class VoteDecision:
    pick: int
    group: int
    members: tuple[int, ...]
    runner_up: int
    margin: float
    disagreement: bool
    inspection_note: str


def select(replies):
    """Largest pairwise-compatible group, not a chained radius neighborhood.

Ties use lowest sample indices. Winner is a coordinate medoid for spatial tools,
otherwise first member. No valid group preserves sample zero with group=0; the
caller must handle malformed actions as it normally would. This never emits WAIT.
"""
    if not 1 <= len(replies) <= 9:
        raise ValueError('Expected 1..9 candidate replies')
    valid = [i for i, r in enumerate(replies) if same_reply(r, r)]
    members = _largest_group(valid, replies)
    runner_up = len(_largest_group([i for i in valid if i not in members], replies))
    pick = members[0] if members else 0
    if members and replies[pick][0]['name'] in CLICKS | {'drag', 'scroll'}:
        pick = min(members, key=lambda i: (sum(math.dist(_xy(replies[i][0]['args']),
                          _xy(replies[j][0]['args'])) for j in members), i))
    disagreement = len(members) < len(replies)
    note = ('Candidates disagree or lack comparable evidence. Use an ordinary observation '
            'or local inspection to resolve the visible ambiguity before a consequential '
            'action; disagreement alone is not proof of failure or a reason to call Opus.'
            if disagreement else '')
    return VoteDecision(pick, len(members), members, runner_up,
                        (len(members) - runner_up) / len(replies), disagreement, note)


def needs_more_samples(replies, max_samples=5):
    """Conservative 3→5 screen: skip extra samples only for unanimous support.

This is a candidate policy, not a calibrated confidence estimate. All three can
share an error. Calling select alone does not authorize execution or escalation.
"""
    if not 3 <= max_samples <= 9:
        raise ValueError('max_samples must be 3..9')
    return len(replies) < max_samples and select(replies).disagreement
