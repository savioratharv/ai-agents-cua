import json
import hashlib
from scripts.probe_paired_report import build, paired


def test_native_takeover_cost_and_shared_plans_not_double_counted(tmp_path):
    manifest=tmp_path/'manifest.json'
    manifest.write_text(json.dumps({'tasks':[{'task':'T','repeats':[1]}]}))
    costs={'holo_probe':(.03,False), 'paired_stall':(0,True), 'paired_check':(.04,True)}
    for arm,(cost,reused) in costs.items():
        d=tmp_path/'T'/f'{arm}-r1';d.mkdir(parents=True)
        stats={'opus_usd':cost,'shared_plan_usd':.03,'shared_plan_reused':reused}
        (d/'result.json').write_text(json.dumps({'status':'done','score':1,'router':stats}))
        # Native Opus records lack who; they must still count.
        calls=[{'cost_usd':cost}] if cost else []
        response={'router':[{'opus':'plan','usd':.03}]} if not reused else {}
        (d/'traj.jsonl').write_text(json.dumps({'step':1,'calls':calls,'response':json.dumps(response)})+'\n')
    cache=tmp_path/'shared_plans';cache.mkdir()
    seed=int(hashlib.sha256(b'g4/T/1').hexdigest()[:8],16)
    (cache/f'{seed}-60.json').write_text(json.dumps({'usd':.03}))
    r=build(tmp_path,manifest)
    assert r['physical_api_usd_lower_bound']==.07
    assert r['logged_paid_calls']==2
    assert r['arms']['paired_check']['standalone_api_usd_scored']==.07
    assert r['arms']['holo_probe']['standalone_api_usd_scored']==.03
    assert r['all_arm_common_completed']==1


def test_pairing_only_uses_common_keys_and_task_clusters():
    a={('T',1):{'score':1},('T',2):{'score':1},('U',1):{'score':0}}
    b={('T',1):{'score':0},('T',2):{'score':0},('missing',1):{'score':1}}
    p=paired(a,b)
    assert p['paired_attempts']==2 and p['task_clusters']==1
    assert p['a_only_pass']==2 and p['b_only_pass']==0
    assert p['task_sign_flip_p']==1
