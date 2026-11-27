"""Pinned strongest measured baseline, plus optional assistive Holo checks."""
import copy
import hashlib
import json
from pathlib import Path
import threading
from harness import opus_agent as shared_spend
from harness.anirudh_reference import opus_agent as opus
# Keep the runner's existing run-wide API stop accounting complete.
opus.SPEND = shared_spend.SPEND
opus._spend_lock = shared_spend._spend_lock
from harness.anirudh_reference.router import Router, Advisor
from harness.anirudh_reference.holo_agent import HoloAgent

_LOCK = threading.Lock()
CHECKS = '''\nAlongside your normal action, compare the current screenshot against the current
stage of the supplied plan and the user's exact constraints. Report checkpoint
status ON_TRACK, MET, NOT_MET, or UNCERTAIN, with the expected state and visible
evidence. NOT_MET means an observed failed action or contradiction, not an
unfinished future stage. Do not treat intention, agreement, or an attempted action
as observed success. Use an ordinary local inspection/correction when needed.
Before finishing, check the actual requested outcome, not a substitute. Preserve
the plan's infeasibility instructions. Use the existing action tools.
'''

class CheckedHolo(HoloAgent):
    def __init__(self, *args, checks=False, **kwargs):
        self.checks = checks
        super().__init__(*args, **kwargs)
        if checks:
            self.tools = copy.deepcopy(self.tools)
            for tool in self.tools:
                params = tool['function']['parameters']
                params['properties']['progress'] = {'type':'object','properties':{
                    'status':{'type':'string','enum':['ON_TRACK','MET','NOT_MET','UNCERTAIN']},
                    'expected':{'type':'string'},'evidence':{'type':'string'}},
                    'required':['status','expected','evidence']}
                params['required'].append('progress')

    def reset(self, *args, **kwargs):
        super().reset(*args, **kwargs)
        self.report = None

    def predict(self, instruction, obs):
        self.report = None
        response, actions = super().predict(instruction + (CHECKS if self.checks else ''), obs)
        if self.checks:
            for call in self.last_parsed:
                report = call.get('args', {}).pop('progress', None)
                if (isinstance(report, dict) and report.get('status') in ('ON_TRACK','MET','NOT_MET','UNCERTAIN')
                    and all(isinstance(report.get(k),str) and report[k].strip() for k in ('expected','evidence'))):
                    self.report = report
        return response, actions

class AdditiveRouter(Router):
    def __init__(self, *args, shared_plan_dir=None, checkpoint_advice=False, **kwargs):
        self.checkpoint_advice = checkpoint_advice
        self.plan_dir = Path(shared_plan_dir) if shared_plan_dir else None
        super().__init__(*args, **kwargs)

    def reset(self, *args, **kwargs):
        super().reset(*args, **kwargs)
        self.checkpoint_reports = []
        self.stats.update(checkpoint_checks=0, checkpoint_missing=0, checkpoint_advice=0)

    def _opus(self, kind, system, text, png):
        if kind == 'advice' and self.checkpoint_advice:
            recent = self.checkpoint_reports[-2:]
            # Two consecutive reports allow a normal Holo correction in between.
            if (len(recent) == 2 and all(r and r['status'] == 'NOT_MET' for r in recent)
                    and recent[0]['expected'].strip().casefold() == recent[1]['expected'].strip().casefold()):
                evidence = [{k: r[k][:500] for k in ('status', 'expected', 'evidence')} for r in recent]
                text += ('\n\nHolo reported this mismatch on its previous two observations '
                         '(before their actions). These are unverified model reports; '
                         'the latest action may have corrected it. Compare with the current '
                         'screenshot rather than assuming it still holds:\n' + json.dumps(evidence))
                self.stats['checkpoint_advice'] += 1
                self.events.append({'checkpoint_advice_context': evidence})
        if kind != 'plan' or self.plan_dir is None:
            return super()._opus(kind, system, text, png)
        key = hashlib.sha256((system+'\n'+text).encode()).hexdigest()
        path = self.plan_dir / (key+'.json')
        with _LOCK:
            if path.exists():
                saved = json.loads(path.read_text())
                self.stats.update(shared_plan_reused=1, shared_plan_usd=saved['usd'])
                self.events.append({'shared_plan_reused':True,'plan_sha256':saved['sha256']})
                return saved['plan']
            before = self.stats['opus_usd']
            plan = super()._opus(kind,system,text,png)
            usd = round(self.stats['opus_usd']-before,5)
            self.plan_dir.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps({'plan':plan,'usd':usd,'sha256':hashlib.sha256(plan.encode()).hexdigest()}))
            self.stats['shared_plan_usd'] = usd
            return plan

    def predict(self, instruction, obs):
        response, actions = super().predict(instruction,obs)
        if self.holo.checks and self.takeover is None:
            report = self.holo.report
            self.checkpoint_reports.append(copy.deepcopy(report))
            self.stats['checkpoint_checks'] += 1
            self.stats['checkpoint_missing'] += report is None
        return response,actions
