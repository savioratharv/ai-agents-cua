"""Pre-execution transition gates, with model-reported (not oracle) evidence."""
import json
import re

from harness.router import Router, parse_json_decision, COOLDOWN

PLAN_PROMPT = '''Plan this Ubuntu desktop task for Holo in at most {max_steps} actions.
Return one JSON object, under 350 words:
{{"plan":"short numbered procedure with observable milestones",
"gates":[{{"id":"G1","tool":"click","target_contains":"OK",
"condition":"what must visibly be true BEFORE this action",
"inspect":"how to expose that state without committing the change"}}]}}
Provide at most three gates with distinct, non-overlapping selectors at consequential transitions, such as applying a transformation,
overwriting data, or saving to a destination. Use UI labels from the task/current screen, not
coordinates or invented controls. tool is click, double_click, hotkey, type, or answer.
For click use a distinctive substring of its element label; hotkey uses e.g. ctrl+s;
type matches a distinctive substring of the proposed text. An empty substring matches every
call of that tool, so use it only for answer. A final completion gate is supplied separately.
Preserve source data unless modification is requested. Include exact gate IDs in the procedure.
Holo must inspect and report progress.checkpoint=gate ID, status=MET, and current visible evidence
before crossing that gate. Unobservable conditions are not MET. No evaluator access or guessed answers.
'''
FINISH_GATE = dict(id='FINISH', tool='answer', target_contains='',
                   condition='Every requested property is visibly checked and any requested output is saved.',
                   inspect='Inspect the actual result and required saved state before declaring completion.')


def parse_plan(text):
    obj = parse_json_decision(text, ('plan', 'gates'))
    if not isinstance(obj.get('plan'), str) or not obj['plan'].strip():
        raise ValueError('Missing execution plan')
    gates = obj.get('gates')
    if not isinstance(gates, list) or len(gates) > 3:
        raise ValueError('Expected at most three transition gates')
    ids = {'FINISH'}
    selectors = []
    for gate in gates:
        if not isinstance(gate, dict) or any(not isinstance(gate.get(k), str) for k in
                ('id', 'tool', 'target_contains', 'condition', 'inspect')):
            raise ValueError('Malformed gate')
        if (not gate['id'] or gate['id'] in ids or gate['tool'] not in
                ('click', 'double_click', 'hotkey', 'type', 'answer') or
                not gate['condition'].strip() or not gate['inspect'].strip() or
                (gate['tool'] != 'answer' and not gate['target_contains'].strip())):
            raise ValueError('Invalid gate selector or condition')
        selector = (gate['tool'], gate['target_contains'].casefold())
        if any(selector[0] == tool and (selector[1] in target or target in selector[1])
               for tool, target in selectors):
            raise ValueError('Overlapping selectors require one combined condition')
        selectors.append(selector)
        ids.add(gate['id'])
    # One universal final gate; do not create two conflicting answer IDs.
    obj['gates'] = [g for g in gates if g['tool'] != 'answer'] + [dict(FINISH_GATE)]
    return obj


def matches(gate, call):
    if call.get('name') != gate['tool']:
        return False
    args = call.get('args') or {}
    target = ('+'.join(args.get('keys', [])) if gate['tool'] == 'hotkey' else
              args.get('text', '') if gate['tool'] == 'type' else args.get('element', ''))
    return gate['target_contains'].casefold() in str(target).casefold()


def checkpoint_matches(checkpoint, gate_id, gates):
    """Accept a leading ID plus prose, but never ambiguous or partial IDs."""
    text = checkpoint.strip()
    if not re.match(r'^' + re.escape(gate_id) + r'(?=$|\s|:|\s*-)', text):
        return False
    mentioned = {g['id'] for g in gates if re.search(
        r'(?<!\w)' + re.escape(g['id']) + r'(?!\w)', text)}
    return mentioned == {gate_id}


class TransitionGuard(Router):
    def __init__(self, *args, **kwargs):
        # No shared-plan cache: this structured plan is not interchangeable with Probe's.
        kwargs.pop('shared_plan_dir', None)
        super().__init__(*args, arm='holo_pixel_repair', shared_plan_dir=None, **kwargs)

    def reset(self, *args, **kwargs):
        super().reset(*args, **kwargs)
        self.gates = []
        self.holds = {}
        self.evidence_holds = {}
        self.family = None
        self.unreported_repeats = 0

    def _opus(self, kind, system, text, png):
        if kind == 'plan':
            system = PLAN_PROMPT.format(max_steps=self.max_steps)
        reply = super()._opus(kind, system, text, png)
        if kind == 'plan':
            plan = parse_plan(reply)
            self.gates = plan['gates']
            reply = json.dumps(plan) + '\nBefore each gated action, report its exact ID and CURRENT evidence in progress. No evidence means inspect first. FINISH applies to answer.'
        return reply

    def _start_local_repair(self, reason):
        if self.repair_calls >= 6 or self.max_steps - self.step < 5:
            self.events.append({'repair_skipped': 'repair cap or insufficient continuation time'})
            return False
        return super()._start_local_repair(reason)

    def _repair(self, instruction, obs):
        if self.repair_calls >= 6 or self.repair_left <= 0:
            self.repair_left = 0
            return None
        return super()._repair(instruction, obs)

    def predict(self, instruction, obs):
        history_length = len(self.history)
        response, actions = super().predict(instruction, obs)
        # Opus actions already passed through the explicit coordinate adapter.
        if any(e.get('actor') == 'opus' for e in self.events):
            self.family = None
            self.unreported_repeats = 0
            return response, actions
        calls = self.holo.last_parsed
        progress = self.holo.last_progress
        valid = bool(progress and progress.get('evidence', '').strip())
        family = calls[0].get('name') if len(calls) == 1 else None
        if family in ('drag', 'click', 'double_click', 'type') and not valid:
            self.unreported_repeats = self.unreported_repeats + 1 if family == self.family else 1
        else:
            self.unreported_repeats = 0
        self.family = family
        matched = [g for g in self.gates if any(matches(g, c) for c in calls)]
        unmet = [g for g in matched if not (len(calls) == 1 and valid and
                 checkpoint_matches(progress['checkpoint'], g['id'], self.gates) and progress['status'] == 'MET')]
        if not unmet and self.unreported_repeats < 4:
            if matched:
                for gate in matched:
                    self.holds.pop(gate['id'], None)
                    self.evidence_holds.pop(gate['id'], None)
                self.events.append({'transition_allowed': [g['id'] for g in matched], 'evidence_source': 'Holo current report'})
                return json.dumps({'agent_response': response, 'router': self.events}), actions
            return response, actions
        gate = unmet[0] if unmet else dict(id='MISSING_PROGRESS', condition='Repeated operations must have observed progress.',
                                        inspect='Inspect what changed and report current evidence; do not repeat the same operation blindly.')
        key = gate['id']
        self.holds[key] = self.holds.get(key, 0) + 1
        protocol_only = bool(unmet and valid and progress['status'] == 'MET')
        if protocol_only:
            self.evidence_holds.pop(key, None)
        else:
            self.evidence_holds[key] = self.evidence_holds.get(key, 0) + 1
        reason = f"Gate {key}: {gate['condition']} Inspect: {gate['inspect']}"
        if protocol_only:
            reason += f' Report one action with progress.checkpoint={key!r}; describe observations in progress.evidence. This is a report-format correction, not a request for Opus repair.'
        self.holo.discard_last_actions('NOT EXECUTED. ' + reason)
        self.holo.last_parsed = []
        del self.history[history_length:]
        self.holo.note = reason + ' Use an inspection action first. Cite the exact gate ID and current evidence before retrying.'
        self.stats['transition_holds'] = self.stats.get('transition_holds', 0) + 1
        self.events.append({'transition_held': key, 'proposed': calls, 'reason': reason,
                            'hold_kind': 'protocol' if protocol_only else 'evidence'})
        if (not protocol_only and self.evidence_holds.get(key, 0) >= 2 and self.stats['takeovers'] < 2 and
                self.step - self.last_advice_step >= COOLDOWN):
            self._start_local_repair('Unresolved pre-execution gate, not proof of failure: ' + reason)
        # A held Holo call still consumes one episode step. The runner executes only WAIT.
        return json.dumps({'agent_response': response, 'router': self.events}), ['WAIT']
