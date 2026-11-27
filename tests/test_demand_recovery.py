import copy
from types import SimpleNamespace
from harness.demand_recovery import RecoveryRouter
from harness.contingency_plan import Advisor
from harness.llm import CallLog
from harness.offline import png
from harness.voting_reference.router import PLAN_PROMPT, ADVICE_PROMPT
from test_contingency_plan import build


def test_no_recovery_during_normal_initial_plan_and_no_clock_only_advice():
    r, client, adv = build(RecoveryRouter)
    r.predict('Task', {'screenshot': png('initial')})
    assert r.plan_prompt == PLAN_PROMPT
    assert r.stats['opus_calls'] == 1
    r.step = 30; r.history = []; r.prev_small = None
    assert r._stall_signal(png('fresh')) is None
    assert r.stats['scheduled_advice_skipped'] == 1
    r.history = ['step 1: click(x)', 'step 2: click(x)', 'step 3: click(x)']
    assert 'repeated' in r._stall_signal(png('changed'))


def test_context_retained_cache_prefix_stable_and_reset_isolates_tasks():
    r, _, _ = build(RecoveryRouter)
    requests=[]
    def create(**kwargs):
        requests.append(copy.deepcopy(kwargs))
        return SimpleNamespace(usage=SimpleNamespace(input_tokens=10, output_tokens=10,
            cache_read_input_tokens=0, cache_creation_input_tokens=0), stop_reason='end_turn',
            content=[SimpleNamespace(type='text', text='Use menu B; verify label; resume step 2.')])
    log=CallLog()
    r.advisor=Advisor(SimpleNamespace(messages=SimpleNamespace(create=create)),log)
    r.events=[];r.task_text='Task: A';r.plan='Original precise plan';r.cache_recovery=True
    r.step=4;r.history=['step 1: click(A)', 'step 2: click(A)', 'step 3: click(A)']
    sys=r._system(ADVICE_PROMPT,why='it repeated the same action 3 times')
    r._opus('advice',sys,'unused',png('before'))
    r.step=8;r.history.append('step 7: click(B)')
    r._opus('advice',sys,'unused',png('after'))
    a,b=[x['messages'][0]['content'] for x in requests]
    assert a[0] == b[0] and a[0]['cache_control']=={'type':'ephemeral'}
    assert 'Use menu B' in b[1]['text'] and 'click(B)' in b[1]['text']
    assert 'click(A)' not in b[1]['text']
    assert a[2] != b[2]  # current screen, not old evidence
    assert r.stats['opus_calls']==2 and len(log.calls)==2
    r.reset();assert r.recovery_history == [] and r.recovery_history_cursor==0


def test_shared_plan_accounting_and_exact_plan_reuse(tmp_path):
    a,_,adv=build(RecoveryRouter);b,_,badv=build(RecoveryRouter)
    a.shared_plan_dir=b.shared_plan_dir=tmp_path
    a.events=[];b.events=[]
    p=a._opus('plan',a._system(a.plan_prompt),'Task: same',png('initial'))
    q=b._opus('plan',b._system(b.plan_prompt),'Task: same',png('initial'))
    assert p==q and len(badv.asked)==0
    assert b.stats['shared_plan_reused']==1
    assert a.stats['shared_plan_usd']==b.stats['shared_plan_usd']
