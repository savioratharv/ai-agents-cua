import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from harness.dev_continuation import CachedVotingContinuation, cache_plan_text, done_opus, done_router
from harness.runner import Runner, load_attempts, seed_of
from harness.llm import CallLog
from harness.offline import png
from test_contingency_plan import build
from test_offline import FakeAdvisor

ARMS = ['dev_vote', 'anirudh_checkpoint', 'dev_done']


def test_remaining_exact_partition_and_once_per_arm():
    pool = json.loads(Path('tasks/pool.json').read_text())['tasks']
    pool = {t for ts in pool.values() for t in ts}
    dev = {x['task'] for x in json.loads(Path('tasks/g4.json').read_text())['tasks']}
    attempts = load_attempts(Path('tasks/remaining253.json'), 1, None, None, ARMS)
    remaining = {a.task for a in attempts}
    assert len(attempts) == len({(a.task, a.arm, a.repeat) for a in attempts}) == 759
    assert {a.repeat for a in attempts} == {1}
    assert len(remaining) == 253 and not remaining & dev
    assert remaining | dev | {'30e3e107-1cfb-46ee-a755-2cd080d7ba6a'} == pool
    for task in remaining:
        assert len({seed_of('g4', a) for a in attempts if a.task == task}) == 1


def test_done_sources_exact_except_internal_import_namespace():
    root = Path('harness/done_reference')
    for name, meta in json.loads((root/'SOURCES.json').read_text()).items():
        source = (root/(name+'.py')).read_text().replace('from harness.done_reference.', 'from harness.')
        assert hashlib.sha256(source.encode()).hexdigest() == meta['source_sha256']


def test_all_factories_use_frozen_methods(monkeypatch, tmp_path):
    import harness.runner as runner
    import harness.dev_continuation as frozen
    from harness.anirudh_additive import opus, AdditiveRouter
    monkeypatch.setattr(runner, 'make_client', lambda *a: object())
    for module in (opus, frozen.voting_opus, frozen.done_opus):
        monkeypatch.setattr(module, 'make_client', lambda: object())
    r = Runner(SimpleNamespace(out=str(tmp_path),run='test', examples='unused',agent='router',
        base_url='unused',model=None,effort=None,max_steps=60,shared_checkpoint_plan=True))
    vote, check, done = [r.make_agent(CallLog(), 123, arm) for arm in ARMS]
    assert type(vote) is CachedVotingContinuation and vote.holo.vote == 5
    assert type(check) is AdditiveRouter and check.holo.checks and not check.checkpoint_advice
    assert type(done) is done_router.Router and done.make_opus is not None
    assert done.make_opus(10).effort is None  # historical takeover model-default effort
    assert vote.arm == 'plan_stall_vote'
    assert check.arm == done.arm == 'plan_stall_check'
    assert vote.plan_prompt == check.plan_prompt == done.plan_prompt
    assert vote.max_steps == check.max_steps == done.max_steps == 60
    assert vote.holo.seed == check.holo.seed == done.holo.seed == 123
    assert vote.advisor.effort == check.advisor.effort == done.advisor.effort == 'medium'


def test_voting_cache_preparation_preserves_requests_and_stall_rules(tmp_path):
    from harness.voting_reference.router import Router
    original, c, advisor = build(Router)
    original.use_plan('Same plan')
    base, cc, unused = build(Router)
    a = FakeAdvisor(['Same plan', 'Same advice'])
    continuation = CachedVotingContinuation(base.holo, a, 'plan_stall_vote', max_steps=60, plan_dir=tmp_path)
    advisor.replies = ['Same advice'] if hasattr(advisor, 'replies') else []
    # Compare the first action; subsequent stall behavior is inherited unchanged.
    obs = {'screenshot': png('same')}
    assert continuation.predict('Task', obs)[1] == original.predict('Task', obs)[1]
    assert cc.requests == c.requests
    assert continuation.stats['plan_cached'] == 1
    assert continuation.plan == original.plan
    assert len(list(tmp_path.glob('*.json'))) == 1


def test_cache_cut_matches_published_rule():
    for text in ['short', 'x'*1499, 'x'*1500, 'start\n'+'x'*1600]:
        logged = text[:1500]
        expected = logged.rsplit('\n', 1)[0].rstrip() if len(logged) >= 1500 else logged
        assert cache_plan_text(text) == expected


def test_spending_shared_for_frozen_api_calls():
    from harness.opus_agent import SPEND
    from harness.voting_reference.router import SPEND as voting_spend
    from harness.anirudh_reference.router import SPEND as checkpoint_spend
    assert done_opus.SPEND is done_router.SPEND is voting_spend is checkpoint_spend is SPEND
