"""Launch adapters for the three frozen dev-set methods; no routing changes."""
import hashlib
import json
from pathlib import Path

from harness import opus_agent as spend
from harness.done_reference import opus_agent as done_opus
from harness.done_reference import router as done_router

for module in (done_opus, done_router):
    module.SPEND = spend.SPEND
    module._spend_lock = spend._spend_lock

from harness.contingency_plan import HoloAgent as VotingHolo, Advisor as VotingAdvisor, opus as voting_opus
from harness.voting_reference.router import Router as VotingRouter
from harness.done_reference.holo_agent import HoloAgent as DoneHolo


def cache_plan_text(plan):
    """Exact tasks/make_plan_cache.py rule from the voting dev run."""
    plan = plan[:1500]
    return plan.rsplit('\n', 1)[0].rstrip() if len(plan) >= 1500 else plan


class CachedVotingContinuation(VotingRouter):
    """Prepare the absent step-zero cache, then run the unmodified voting agent.

    New tasks have no g4-esc60 trajectory. Generate only that initial plan using
    the same planner and initial observation, apply its original cache rule,
    and persist it before the first Holo action. No recovery branch is added.
    """
    def __init__(self, *args, plan_dir, **kwargs):
        self.plan_dir = Path(plan_dir)
        self.plan_seed = kwargs.get('seed', 0)
        super().__init__(*args, **kwargs)

    def predict(self, instruction, obs):
        if self.step == 0 and self.cached_plan is None:
            system = self._system(self.plan_prompt)
            text = f'Task: {instruction}'
            key = hashlib.sha256((str(self.plan_seed)+'\n'+system+'\n'+text).encode()).hexdigest()
            path = self.plan_dir / (key+'.json')
            if path.exists():
                saved = json.loads(path.read_text())
            else:
                full, cost = self.advisor.ask(system, text, obs['screenshot'])
                saved = {'full_plan': full, 'plan': cache_plan_text(full), 'usd': cost}
                self.plan_dir.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(saved))
                self.stats['plan_preparation_usd'] = cost
            self.stats['attributed_plan_usd'] = saved['usd']
            self.use_plan(saved['plan'])
        return super().predict(instruction, obs)
