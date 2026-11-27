"""Exact upstream voting baseline, with optional conditional recovery in its plan."""
from harness import opus_agent as shared_spend
from harness.voting_reference import opus_agent as opus
opus.SPEND = shared_spend.SPEND
opus._spend_lock = shared_spend._spend_lock
from harness.voting_reference import router as reference_router
reference_router.SPEND = shared_spend.SPEND
reference_router._spend_lock = shared_spend._spend_lock
from harness.voting_reference.router import Router, Advisor
from harness.voting_reference.holo_agent import HoloAgent

RECOVERY = '''
Keep the primary plan above intact. Within the same response, add at most two
short conditional recovery branches for likely UI obstacles in this task.
For each, specify: the primary step it applies to; a concrete observable failure
condition; one alternate UI route; and the state from which to resume the primary
plan. State any safe reset needed before switching routes. Do not invent controls
or substitute a weaker outcome. Distinguish a failed action from a step not yet
attempted. Use a branch only when its condition is observed, not merely because
it exists. Try each applicable branch once; if unresolved, report the specific
obstacle when the existing advisor intervenes. Preserve infeasibility guidance.
Do not add alternative complete plans, new tool permissions, or extra model calls.
'''

class ContingencyRouter(Router):
    def __init__(self, *args, recovery=False, **kwargs):
        super().__init__(*args, **kwargs)
        if recovery:
            self.plan_prompt += RECOVERY
