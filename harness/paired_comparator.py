"""Atharv's policy, with only its planning call replaced by a shared checkpoint plan.

Policy source: 8a2baee. The common-plan condition is explicitly a controlled
adaptation, not a reproduction of the independently planned historical runs.
"""
import json
from pathlib import Path

from harness.atharv_comparator import Router as AtharvRouter
from harness.router import CHECKPOINT_PLAN_PROMPT, _PLAN_LOCK


class PairedComparator(AtharvRouter):
    def __init__(self, *args, shared_plan_dir, **kwargs):
        self.shared_plan_dir = Path(shared_plan_dir)
        self.plan_seed = kwargs.get('seed', 0)
        super().__init__(*args, **kwargs)

    def _opus(self, kind, system, text, png):
        if kind != 'plan':
            return super()._opus(kind, system, text, png)
        instruction = text.removeprefix('Task: ')
        cache = self.shared_plan_dir / f'{self.plan_seed}-{self.max_steps}.json'
        with _PLAN_LOCK:
            if cache.exists():
                saved = json.loads(cache.read_text())
                if saved['instruction'] != instruction:
                    raise ValueError('Shared plan seed collision')
                self.stats['shared_plan_reused'] = 1
                self.stats['shared_plan_usd'] = saved['usd']
                self.events.append({'shared_plan': True})
                return saved['plan']
            before = self.stats['opus_usd']
            plan = super()._opus(kind, CHECKPOINT_PLAN_PROMPT.format(max_steps=self.max_steps), text, png)
            cost = round(self.stats['opus_usd'] - before, 5)
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({'instruction': instruction, 'plan': plan, 'usd': cost}))
            self.stats['shared_plan_usd'] = cost
            return plan
