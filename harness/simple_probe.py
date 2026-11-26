"""Detailed plans and advisory checkpoints, without pre-action format gates."""
from harness.router import Router

PLAN_PROMPT = '''Plan this desktop task for a smaller model in at most {max_steps} actions.
Use plain text and provide enough detail for reliable execution: exact UI labels,
source ranges, output destinations, prerequisites, and recovery alternatives where
relevant. Preserve source data. Prefer reliable supported shortcuts and batch
entry over long menu sequences, without omitting necessary steps. Include
checkpoints only at consequential stages, phrased:
WHEN [specific dialog or stage], EXPECT [visible value/state], IF WRONG [one local
inspection or correction]. A future unfinished stage is not a failed checkpoint.
End with a brief check of requested output and saved state. No gate IDs, JSON,
guessed coordinates, evaluator access, or calls to another model in the plan.
'''


class SimpleProbe(Router):
    def __init__(self, *args, **kwargs):
        self.focus_check = kwargs.pop('focus_check', False)
        cache = kwargs.pop('shared_plan_dir', None)
        super().__init__(*args, arm='holo_pixel_repair', shared_plan_dir=cache, **kwargs)

    def reset(self, *args, **kwargs):
        super().reset(*args, **kwargs)
        self.previous_status = None
        self.holo.precondition_prompt = ("\nAlso check unexpected dialogs, failed clicks, changed selections, and suspicious "
            "results as they arise, even outside planned checkpoints. Use your normal next action "
            "to inspect or correct them and report visible evidence in progress. UNCERTAIN calls "
            "for inspection, not an automatic request for Opus. Before finishing, inspect the "
            "requested output and saved state. No extra report schema or exact IDs are required.\n")

        if self.focus_check:
            self.holo.precondition_prompt += (
                "\nBefore typing, identify the intended input control and check evidence that it "
                "currently has focus. Navigation, tab changes and closing dialogs can move focus. "
                "If focus is not established, use a normal click or supported shortcut to focus "
                "the intended control first; inspect the resulting screen before typing. "
                "Do not mistake the effect you intend to cause for an already observed fact. "
                "After typing, compare the visible change with the intended destination and "
                "preserve unrelated source content. Correct a wrong-target edit locally before "
                "continuing. Agreement among candidates is not evidence of input focus. "
                "Do not repeatedly refocus a control when current evidence already establishes "
                "focus. Use ordinary actions and progress reports, with no extra schema.\n")

    def _opus(self, kind, system, text, png):
        if kind == 'plan':
            system = PLAN_PROMPT.format(max_steps=self.max_steps)
        return super()._opus(kind, system, text, png)

    def _eligible(self):
        return self.stats['takeovers'] < 1 and self.repair_calls < 4 and self.max_steps - self.step >= 5

    def _defer_for_inspection(self, kind, reason, checkpoint):
        # Missing reports never enter this path. Uncertainty is not a failure.
        # Report-triggered repair needs two consecutive explicit contradictions,
        # with an ordinary local action between them; no exact checkpoint IDs.
        if kind == 'report':
            status = (self.holo.last_progress or {}).get('status')
            if status != 'NOT_MET' or self.previous_status != 'NOT_MET' or not self._eligible():
                self.holo.note = ('Inspect the current stage or make one local correction. '
                                  'Report NOT_MET only for a visible failed action or contradiction; '
                                  'unfinished future steps are ON_TRACK. No special checkpoint IDs required.')
                return True
            return False
        if not self._eligible():
            return True
        return super()._defer_for_inspection(kind, reason, checkpoint)

    def _start_local_repair(self, reason):
        if not self._eligible():
            return False
        started = super()._start_local_repair(reason)
        # One recovery episode; allow assessment + handback inside four calls.
        self.repair_left = min(4 - self.repair_calls, self.max_steps - self.step - 1)
        return started

    def predict(self, instruction, obs):
        result = super().predict(instruction, obs)
        self.previous_status = (None if any(e.get('actor') == 'opus' for e in self.events)
                                else (self.holo.last_progress or {}).get('status'))
        return result
