"""Add workflow recurrence and bounded completion review to the fixed voting policy."""
import json
from harness.demand_recovery import RecoveryRouter
from harness.voting_reference.router import VERIFY_PROMPT, parse_verdict


class WorkflowEvidence:
    def __init__(self):
        self.actions = []

    def record(self, calls):
        for call in calls:
            args = dict(call.get('args') or {})
            args.pop('element', None)  # descriptive wording is not an executed action
            for key in ('x', 'y', 'to_x', 'to_y'):
                if isinstance(args.get(key), (int, float)):
                    args[key] = round(args[key] / 10) * 10
            self.actions.append((call.get('name'), json.dumps(args, sort_keys=True)))
        self.actions = self.actions[-36:]

    def signal(self):
        recent = self.actions[-10:]
        if len(recent) == 10 and all(n in ('click', 'double_click') for n, _ in recent) and len(set(recent)) <= 3:
            return 'ten consecutive clicks revisit at most three targets; inspect whether the intended setting actually changed'
        for width in range(1, 13):
            repeats = 5 if width == 1 else 3
            tail = self.actions[-repeats * width:]
            if len(tail) != repeats * width:
                continue
            block = tail[-width:]
            # Repeated scrolling/typing can be productive. Require a navigation
            # operation, and three complete identical workflows, not clock time.
            if not any(name in ('click', 'double_click', 'hotkey') for name, _ in block):
                continue
            if all(tail[i:i + width] == block for i in range(0, len(tail), width)):
                return f'the same {width}-action workflow repeated {repeats} times despite changing screens; inspect whether its intended result occurred'
        for width in range(4, 13):
            tail = self.actions[-2 * width:]
            if len(tail) != 2 * width or tail[:width] != tail[width:]:
                continue
            block = tail[width:]
            if any(n == 'type' for n, _ in block) and any(n == 'hotkey' and ('delete' in a or 'backspace' in a or '"z"' in a) for n, a in block):
                return 'the same destructive reset and re-entry workflow repeated twice; check whether previous work is being erased'
        return None


class WorkflowRecoveryRouter(RecoveryRouter):
    def reset(self, *args, **kwargs):
        super().reset(*args, **kwargs)
        self.workflow = WorkflowEvidence()
        self.completion_challenged = False
        self.inspection_actions = 0
        self.completion_verified = False

    def _stall_signal(self, png):
        local = super()._stall_signal(png)
        return self.workflow.signal() or local

    def _opus(self, kind, *args):
        reply = super()._opus(kind, *args)
        if kind == "advice":
            self.workflow = WorkflowEvidence()
        return reply

    def predict(self, instruction, obs):
        response, actions = super().predict(instruction, obs)
        calls = getattr(self.holo, 'last_parsed', [])
        self.workflow.record(calls)
        if 'DONE' not in actions:
            if self.completion_challenged:
                self.inspection_actions += sum(c.get('name') not in ('answer', 'infeasible', 'wait') for c in calls)
            return response, actions
        feedback = None
        if not self.completion_challenged:
            self.completion_challenged = True
            self.stats['completion_checks'] = 1
            feedback = ('Before finishing, inspect the saved result against EACH requirement in the original task. '
                        'Use a concrete UI inspection such as selecting the relevant cell, object, property or saved file. '
                        'Check exact values, ordering, formatting and save location where requested; issued actions and '
                        'agreement between samples are not proof. Fix discrepancies, save if needed, then report '
                        'what you actually observed. Do not change an already correct result merely to satisfy this check.')
        elif not self.inspection_actions and not self.completion_verified:
            self.completion_verified = True
            reply = self._opus('verify', self._system(VERIFY_PROMPT, claim='the task is complete'),
                               f'Task: {instruction}\nOriginal plan:\n{self.plan}\nRecent actions:\n{self._recent()}', obs['screenshot'])
            self.stats['verifies'] += 1
            out = json.loads(response)
            out['router'] = self.events
            response = json.dumps(out)
            accept, reason = parse_verdict(reply)
            if not accept:
                feedback = reason
        if feedback:
            self.holo.reject_finish(feedback)
            self.holo.note = feedback
            self.stats['rejections'] += 1
            actions = [a for a in actions if a != 'DONE'] or ['WAIT']
            out = json.loads(response)
            out['router'] = self.events + [{'completion_review': feedback}]
            response = json.dumps(out)
        return response, actions
