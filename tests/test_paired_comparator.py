"""Checks for the shared-plan adaptation of Atharv's frozen policy."""
import json
import pytest
from test_offline import FakeAdvisor, FakeClient, _resp, _call
from harness.holo_agent import HoloAgent
from harness.llm import CallLog
from harness.offline import png
from harness.router import Router
from harness.paired_comparator import PairedComparator


@pytest.mark.parametrize('first', ['probe', 'comparator'])
def test_shared_plan_cross_implementation(tmp_path, first):
    advisors = [FakeAdvisor(['identical plan']), FakeAdvisor([])]
    types = [Router, PairedComparator] if first == 'probe' else [PairedComparator, Router]
    agents = []
    for cls, adv in zip(types, advisors):
        holo = HoloAgent(FakeClient([_resp(tool_calls=[_call(1, 'wait')])]), CallLog())
        arm = 'holo_probe' if cls is Router else 'plan_stall'
        a = cls(holo, adv, arm, seed=42, max_steps=60, shared_plan_dir=str(tmp_path))
        a.predict('T', {'screenshot': png('same')})
        agents.append(a)
    assert agents[0].plan == agents[1].plan == 'identical plan'
    assert len(advisors[0].asked) == 1 and not advisors[1].asked
    assert agents[1].stats['shared_plan_reused'] == 1
    assert agents[1].stats['shared_plan_usd'] == agents[0].stats['opus_usd'] == .01
    assert agents[1].stats['opus_usd'] == 0
    other = PairedComparator(HoloAgent(FakeClient([]), CallLog()), FakeAdvisor([]),
                             'plan_stall', seed=42, max_steps=60, shared_plan_dir=str(tmp_path))
    with pytest.raises(ValueError, match='collision'):
        other.predict('different task', {'screenshot': png('same')})


class FakeOpus:
    def __init__(self):
        self.usd, self.messages, self.texts = 0., [], []
    def predict(self, text, obs):
        self.texts.append(text)
        self.messages.append(text)
        self.usd += .02
        done = len(self.texts) == 2
        return json.dumps({'stop': 'end_turn' if done else 'tool_use',
                           'text': 'RESULT: FIXED' if done else '', 'calls': []}), ['DONE' if done else 'WAIT']


@pytest.mark.parametrize('claim_step,allowance,extra', [(1, 10, 0), (59, 5, 3)])
def test_native_takeover_preserves_policy_and_cost(tmp_path, claim_step, allowance, extra):
    responses = [_resp(tool_calls=[_call(i, 'wait')]) for i in range(claim_step-1)]
    responses.append(_resp(tool_calls=[_call(claim_step, 'answer', content='ok')]))
    made = []
    def make(n):
        made.append((n, FakeOpus()))
        return made[-1][1]
    a = PairedComparator(HoloAgent(FakeClient(responses), CallLog()),
                         FakeAdvisor(['plan'] + ['advice'] * 30), 'plan_stall_check',
                         max_steps=60, make_opus=make, shared_plan_dir=str(tmp_path))
    for i in range(claim_step):
        actions = a.predict('T', {'screenshot': png(str(i))})[1]
    assert actions == ['WAIT'] and made[0][0] == allowance and a.extra_steps == extra
    assert a.predict('T', {'screenshot': png('end')})[1] == ['DONE']
    assert a.stats['takeover_verdict'] == 'FIXED'
    assert a.stats['takeover_usd'] == pytest.approx(.04)
    assert 'Before the task is accepted' in made[0][1].texts[0]
    assert 'doubts' not in made[0][1].texts[0]


def test_exact_same_tasks_two_repeats():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    old = json.loads((root/'tasks/routing_inspect_pilot.json').read_text())['tasks']
    new = json.loads((root/'tasks/probe_paired.json').read_text())['tasks']
    assert {(t['task'], t['domain']) for t in old} == {(t['task'], t['domain']) for t in new}
    assert len(new) == 8 and all(t['repeats'] == [1,2] for t in new)
