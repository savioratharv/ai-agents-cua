"""Recovery only on observed stalls, with compact persistent evidence and optional caching."""
import json
from pathlib import Path
from types import SimpleNamespace

from harness.contingency_plan import Router, Advisor
from harness.router import _PLAN_LOCK
from harness.voting_reference.router import CONTEXT
from harness.stall_evidence import StallEvidence

RECOVERY_SYSTEM = CONTEXT + '''
You are called only after an observed non-progress signal. Keep the original plan.
Use the current screenshot, action record and previous recovery advice to diagnose
this specific obstacle; an unchanged screen is a signal, not proof of failure.
Reply in at most four short sentences: observable obstacle (or insufficient evidence),
one corrective UI route with any safe reset, the visible evidence that correction
worked, and the original plan step to resume. If already on track, say to continue;
do not manufacture a detour or repeat unsuccessful advice. Never claim an action
succeeded merely because it was issued. Describe controls in words, not coordinates.
If impossible, explain why and tell Holo to call infeasible. No alternative full plans.
'''


class RecoveryRouter(Router):
    def __init__(self, *args, cache_recovery=False, shared_plan_dir=None, stall_mode="original", **kwargs):
        self.stall_mode = stall_mode
        self.cache_recovery = cache_recovery
        self.shared_plan_dir = Path(shared_plan_dir) if shared_plan_dir else None
        self.plan_seed = kwargs.get('seed', 0)
        super().__init__(*args, **kwargs)

    def reset(self, *args, **kwargs):
        super().reset(*args, **kwargs)
        self.stall_evidence = StallEvidence()
        self.recovery_history = []
        self.recovery_history_cursor = 0
        self.stats['cache_recovery'] = self.cache_recovery

    def _stall_signal(self, png):
        if self.stall_mode == "guarded":
            why = self.stall_evidence.observe(png, self.history)
            self.stats['local_quiet_observations'] = self.stall_evidence.quiet
            return why
        if self.stall_mode == "baseline":
            return Router._stall_signal(self, png)
        why = super()._stall_signal(png)
        # A step counter alone is not evidence of being stuck.
        if why and why.startswith('it has used '):
            self.stats['scheduled_advice_skipped'] = self.stats.get('scheduled_advice_skipped', 0) + 1
            return None
        return why

    def _opus(self, kind, system, text, png):
        if kind == 'plan':
            self.task_text = text
            if self.shared_plan_dir is None:
                return super()._opus(kind, system, text, png)
            path = self.shared_plan_dir / f'{self.plan_seed}-{self.max_steps}.json'
            with _PLAN_LOCK:
                if path.exists():
                    saved = json.loads(path.read_text())
                    if saved['task'] != text:
                        raise ValueError('Shared plan seed collision')
                    self.stats.update(shared_plan_reused=1, shared_plan_usd=saved['usd'])
                    self.events.append({'shared_plan': True})
                    return saved['plan']
                before = self.stats['opus_usd']
                plan = super()._opus(kind, system, text, png)
                cost = round(self.stats['opus_usd'] - before, 5)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({'task': text, 'plan': plan, 'usd': cost}))
                self.stats['shared_plan_usd'] = cost
                return plan
        if kind != 'advice' or self.stall_mode == 'baseline':
            return super()._opus(kind, system, text, png)
        prefix = self.task_text + '\n\nOriginal plan (unchanged):\n' + self.plan
        delta = self.history[self.recovery_history_cursor:]
        evidence = json.dumps({
            'step': self.step,
            'signal': system.split('The model may be stuck (', 1)[-1].split('). Look', 1)[0],
            'previous_recovery_advice': self.recovery_history,
            'actions_since_previous_advice': delta,
            'progress': 'No independent checkpoint verdict. Judge current screenshot; actions are not proof.'},
            ensure_ascii=False)
        original = self.advisor
        def create(**kwargs):
            # Cache only the stable prefix, never a changing screenshot or fabricated padding.
            static = {'type': 'text', 'text': prefix}
            if self.cache_recovery:
                static['cache_control'] = {'type': 'ephemeral'}
            content = kwargs['messages'][0]['content']
            kwargs['messages'] = [{'role': 'user', 'content': [static, content[0], content[1]]}]
            return original.client.messages.create(**kwargs)
        self.advisor = Advisor(SimpleNamespace(messages=SimpleNamespace(create=create)),
                               original.log, effort=original.effort, retries=original.retries)
        try:
            reply = super()._opus(kind, self._system(RECOVERY_SYSTEM), evidence, png)
        finally:
            self.advisor = original
        self.recovery_history.append({'step': self.step, 'advice': reply})
        self.recovery_history_cursor = len(self.history)
        return reply
