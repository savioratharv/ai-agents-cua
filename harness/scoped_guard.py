"""Experimental scoped preconditions; model reports are not verified UI facts."""
import copy
import json

from harness.gate_contract import decide, normalized
from harness.holo_agent import PROGRESS_TOOLS
from harness.router import Router, parse_json_decision, COOLDOWN
from harness.transition_guard import TransitionGuard, FINISH_GATE

PLAN_PROMPT = '''Plan this desktop task in at most {max_steps} actions. Return JSON under 350 words:
{{"plan":"numbered execution procedure", "gates":[{{"id":"G1","tool":"click",
"target_contains":"OK","scope":"pivot_layout","scope_description":"Pivot Table Layout dialog",
"condition":"required state BEFORE committing","inspect":"how to expose evidence without committing"}}]}}
Use at most three gates, unique IDs and non-overlapping selectors within each scope.
Use tool click, double_click, hotkey, or type. Scope is a short stable identifier
for a visible dialog/UI state; describe its visible identifying cues. Reuse the
same scope ID for the same UI state. No guessed coordinates, evaluator access,
or gates on every routine action. Preserve source data and specify output destinations.
A universal FINISH gate is provided by the harness. Holo reports preconditions
separately from ordinary task progress; an action can be ready before its task step is done.
'''

REPORT_PROMPT = '''
For each action, also provide preconditions: {context, context_evidence, checks}.
context is a gate scope ID when that UI state is visible, OTHER only when visibly
in a different UI state, or empty when unknown. context_evidence describes visible
identifying cues. checks lists {id,status,evidence} for gates applying to THIS
action in THIS context. status is satisfied, violated, or unknown, assessed BEFORE
the proposed action. This is independent of progress: progress can be ON_TRACK
while an action precondition is satisfied. A future unfinished step is not a violation.
Use visible evidence, never confidence or an attempted action as proof. FINISH
applies to every answer in every context. Return exactly one action per turn.
'''

SCOPED_TOOLS = copy.deepcopy(PROGRESS_TOOLS)
for tool in SCOPED_TOOLS:
    params = tool['function']['parameters']
    params['properties']['preconditions'] = {
        'type': 'object', 'properties': {
            'context': {'type': 'string'}, 'context_evidence': {'type': 'string'},
            'checks': {'type': 'array', 'items': {'type': 'object', 'properties': {
                'id': {'type': 'string'},
                'status': {'type': 'string', 'enum': ['satisfied', 'violated', 'unknown']},
                'evidence': {'type': 'string'}}, 'required': ['id', 'status', 'evidence']}}},
        'required': ['context', 'context_evidence', 'checks']}
    params['required'].append('preconditions')


def parse_scoped_plan(text):
    plan = parse_json_decision(text, ('plan', 'gates'))
    if not isinstance(plan['plan'], str) or not plan['plan'].strip():
        raise ValueError('Missing plan')
    if not isinstance(plan['gates'], list) or len(plan['gates']) > 3:
        raise ValueError('Expected at most three gates')
    ids, selectors = {'FINISH'}, []
    for gate in plan['gates']:
        keys = ('id', 'tool', 'target_contains', 'scope', 'scope_description', 'condition', 'inspect')
        if not isinstance(gate, dict) or any(not isinstance(gate.get(k), str) or not gate[k].strip() for k in keys):
            raise ValueError('Malformed scoped gate')
        if gate['id'] in ids or gate['tool'] not in ('click', 'double_click', 'hotkey', 'type') or normalized(gate['scope']) in ('other', '*'):
            raise ValueError('Invalid gate ID, tool or scope')
        selector = (normalized(gate['scope']), gate['tool'], normalized(gate['target_contains']))
        if any(selector[:2] == prev[:2] and (selector[2] in prev[2] or prev[2] in selector[2]) for prev in selectors):
            raise ValueError('Overlapping scoped selectors')
        selectors.append(selector)
        ids.add(gate['id'])
    plan['gates'].append(dict(FINISH_GATE, scope='*', scope_description='Every UI state'))
    return plan


class ScopedGuard(TransitionGuard):
    def reset(self, *args, **kwargs):
        super().reset(*args, **kwargs)
        self.holo.precondition_tools = SCOPED_TOOLS
        self.holo.precondition_prompt = REPORT_PROMPT
        self.local_holds = 0
        self.last_gate_decision = None

    def _opus(self, kind, system, text, png):
        reply = Router._opus(self, kind, PLAN_PROMPT.format(max_steps=self.max_steps) if kind == 'plan' else system, text, png)
        if kind == 'plan':
            plan = parse_scoped_plan(reply)
            self.gates = plan['gates']
            return json.dumps(plan)
        return reply

    def _start_local_repair(self, reason):
        if self.last_gate_decision == 'inspect':
            self.events.append({'repair_skipped': 'Unresolved report requires local inspection, not paid repair'})
            return False
        return super()._start_local_repair(reason)

    def predict(self, instruction, obs):
        history_length = len(self.history)
        response, actions = Router.predict(self, instruction, obs)
        if any(e.get('actor') == 'opus' for e in self.events):
            self.local_holds = 0
            self.last_gate_decision = None
            return response, actions
        decision = decide(self.gates, self.holo.last_parsed, self.holo.last_preconditions)
        self.last_gate_decision = decision.action
        self.events.append({'scoped_gate': decision.action, 'reason': decision.reason,
                            'evidence_source': 'current Holo report'})
        if decision.action == 'allow':
            self.local_holds = 0
            return json.dumps({'agent_response': response, 'router': self.events}), actions
        self.holo.discard_last_actions('NOT EXECUTED. ' + decision.reason)
        self.holo.last_parsed = []
        del self.history[history_length:]
        self.local_holds += 1
        self.holo.note = decision.reason + '\nInspect current state and report preconditions separately from progress.\n' + json.dumps(self.gates)
        self.stats['scoped_holds'] = self.stats.get('scoped_holds', 0) + 1
        if (decision.action == 'repair_candidate' and self.stats['takeovers'] < 2 and
                self.step - self.last_advice_step >= COOLDOWN):
            self._start_local_repair(decision.reason)
        if self.local_holds >= 4:
            # Infrastructure records an agent error, never an invented benchmark success.
            raise RuntimeError('Scoped checks exhausted four local holds; incomplete task, no paid schema repair')
        return json.dumps({'agent_response': response, 'router': self.events}), ['WAIT']
