"""Offline candidate: scoped preconditions independent of task-progress status.

Decisions consume model reports, not verified UI truth.
"""
from dataclasses import dataclass


def normalized(value):
    return ' '.join(value.casefold().split()) if isinstance(value, str) else ''


@dataclass(frozen=True)
class Decision:
    action: str  # allow, inspect, repair_candidate
    reason: str


def decide(gates, calls, report):
    """Never treat missing fields, unknown scope, or progress as failure evidence.

Expected report: {context, context_evidence, checks:[{id,status,evidence}]}.
Status is satisfied/violated/unknown, assessed BEFORE the proposed action.
An empty context denotes unknown. FINISH gates use scope='*'.
repair_candidate is a signal for existing cooldown/budget controls, not a call.
"""
    if len(calls) != 1:
        return Decision('inspect', 'Report one proposed action at a time')
    call = calls[0]
    args = call.get('args') or {}
    target = ('+'.join(args.get('keys', [])) if call.get('name') == 'hotkey'
              else args.get('text', '') if call.get('name') == 'type'
              else args.get('element', ''))
    candidates = [g for g in gates if g['tool'] == call.get('name') and
                  normalized(g['target_contains']) in normalized(target)]
    if not candidates:
        return Decision('allow', 'No action selector matched')
    if not isinstance(report, dict):
        return Decision('inspect', 'Missing current precondition report')
    context = normalized(report.get('context'))
    if not context or not normalized(report.get('context_evidence')):
        return Decision('inspect', 'Identify current UI context with visible evidence')
    known = {normalized(g['scope']) for g in gates if g['scope'] != '*'}
    if context not in known and context != 'other':
        return Decision('inspect', 'Use a plan scope ID, OTHER, or empty for unknown')
    scoped = [g for g in candidates if g['scope'] == '*' or normalized(g['scope']) == context]
    if not scoped:
        return Decision('allow', 'Matching control is in a different reported UI context')
    checks = report.get('checks')
    if not isinstance(checks, list):
        return Decision('inspect', 'Missing precondition checks')
    violations = []
    for gate in scoped:
        matches = [c for c in checks if isinstance(c, dict) and c.get('id') == gate['id']]
        if len(matches) != 1:
            return Decision('inspect', 'Missing or ambiguous gate ID: ' + gate['id'])
        check = matches[0]
        if not normalized(check.get('evidence')) or check.get('status') not in ('satisfied', 'violated'):
            return Decision('inspect', 'Inspect precondition: ' + gate['id'])
        if check['status'] == 'violated':
            violations.append(gate['id'])
    if violations:
        return Decision('repair_candidate', 'Reported contradiction: ' + ', '.join(violations))
    return Decision('allow', 'Current scoped preconditions reported satisfied')
