from types import SimpleNamespace
import json
from harness.holo_agent import HoloAgent
from harness.llm import CallLog
from harness.offline import png
from harness.vote import vote
from test_offline import FakeClient, _resp, _call


def test_selected_action_and_progress_share_same_sample():
    def choice(i,x,status):
        return _resp(tool_calls=[_call(i,'click',element='button',x=x,y=500,
                    progress=dict(status=status,checkpoint='stage',evidence='visible'))]).choices[0]
    response=_resp(tool_calls=[])
    response.choices=[choice(0,100,'NOT_MET'),choice(1,500,'ON_TRACK'),choice(2,505,'ON_TRACK'),
                      choice(3,510,'ON_TRACK'),choice(4,900,'UNCERTAIN')]
    client=FakeClient([response]);h=HoloAgent(client,CallLog(),vote=5);h.check_progress=True
    result,actions=h.predict('Task',{'screenshot':png('a')})
    r=json.loads(result)
    assert r['vote']['group']==3 and r['vote']['pick'] in (1,2,3)
    assert h.last_progress['status']=='ON_TRACK'
    assert len(actions)==1 and len(h.messages[-1]['tool_calls'])==1


def test_disagreement_falls_back_without_holding_or_extra_call():
    calls=[[dict(name='type',args=dict(text=str(i)))] for i in range(5)]
    assert vote(calls)==(0,1)


def test_vote_one_remains_default():
    h=HoloAgent(FakeClient([_resp(tool_calls=[_call(0,'wait')])]),CallLog())
    result,_=h.predict('Task',{'screenshot':png('a')})
    assert 'vote' not in json.loads(result)


def test_adaptive_live_path_keeps_only_selected_sample():
    response=_resp(tool_calls=[])
    response.choices=[_resp(tool_calls=[_call(i,'click',element='OK',x=500+i,y=500,
                      progress=dict(status='ON_TRACK',checkpoint='stage',evidence='visible'))]).choices[0] for i in range(3)]
    h=HoloAgent(FakeClient([response]),CallLog());h.candidate_policy={'adaptive':True};h.check_progress=True
    result,actions=h.predict('Task',{'screenshot':png('a')})
    assert json.loads(result)['vote']['n']==3
    assert len(actions)==1 and len(h.messages[-1]['tool_calls'])==1


def test_five_samples_requested_and_only_winner_executed_and_remembered():
    response = _resp(tool_calls=[])
    response.choices = [_resp(tool_calls=[_call(i, 'type', text=text, press_enter=False,
                        progress=dict(status='ON_TRACK', checkpoint='stage', evidence='visible'))]).choices[0]
                        for i, text in enumerate(['wrong-zero', 'winner', 'winner', 'winner', 'wrong-four'])]
    client = FakeClient([response])
    h = HoloAgent(client, CallLog(), vote=5)
    h.seed = 42
    h.check_progress = True
    result, actions = h.predict('Task', {'screenshot': png('a')})
    request = client.requests[0]
    assert request['n'] == 5 and request['temperature'] == 0.8
    assert request['seed'] == 42001 and request['tool_choice'] == 'required'
    assert json.loads(result)['vote'] == dict(pick=1, group=3, n=5)
    assert len(actions) == 1 and "write('winner'" in actions[0]
    assistant = h.messages[-1]
    assert len(assistant['tool_calls']) == 1
    assert json.loads(assistant['tool_calls'][0]['function']['arguments'])['text'] == 'winner'
    assert len(h.pending_tool_results) == 1
    h.observe('Task', {'screenshot': png('b')})
    history = json.dumps(h.messages)
    assert 'wrong-zero' not in history and 'wrong-four' not in history


def test_router_reset_keeps_voting_enabled_and_progress_schema():
    from harness.simple_probe import SimpleProbe
    from test_offline import FakeAdvisor
    client = FakeClient([])
    h = HoloAgent(client, CallLog())
    h.vote = 5  # runner sets this before constructing the router
    router = SimpleProbe(h, FakeAdvisor([]), max_steps=60)
    router.reset()
    assert h.vote == 5 and h.check_progress
    assert h.candidate_policy is None  # adaptive/diverse code must not run here
