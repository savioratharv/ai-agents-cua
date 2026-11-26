import importlib.util
import json
from pathlib import Path
import pytest
from test_offline import FakeClient, _resp, _call
from test_scoped_guard import PLAN, PROGRESS, report
from harness.offline import png

spec=importlib.util.spec_from_file_location('report_probe',Path(__file__).parents[1]/'scripts/probe_scoped_reports.py')
probe=importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def test_probe_uses_one_call_no_action_execution_and_no_review_leakage(tmp_path):
    client=FakeClient([_resp(tool_calls=[_call(1,'click',element='OK',x=500,y=500,
                         progress=PROGRESS,preconditions=report())])])
    cases=[(dict(id='test',instruction='Configure pivot',expected_context='SECRET_REVIEW_LABEL'),
           probe.parse_scoped_plan(PLAN),png('a'))]
    out=tmp_path/'out.jsonl'
    probe.run(cases,client,out)
    row=json.loads(out.read_text())
    assert row['decision']=='allow' and not row['actions_executed'] and row['opus_calls']==0
    assert len(client.requests)==1 and 'SECRET_REVIEW_LABEL' not in json.dumps(client.requests)
    assert row['context_matches_review'] is False
    with pytest.raises(FileExistsError):
        probe.run(cases,client,out)
    assert len(client.requests)==1


def test_missing_image_and_call_limit_fail_before_network(tmp_path):
    manifest=tmp_path/'manifest.json'
    manifest.write_text(json.dumps(dict(cases=[dict(id='test',instruction='Task',plan=json.loads(PLAN),screenshot='missing.png')])))
    with pytest.raises(FileNotFoundError):
        probe.load_cases(manifest,1)
    with pytest.raises(ValueError):
        probe.load_cases(manifest,0)
