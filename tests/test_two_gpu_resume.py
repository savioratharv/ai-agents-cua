"""Offline deployment bounds and shared-queue resume checks; no model calls."""
import ast
import hashlib
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace

import pytest


def deployment(monkeypatch, replicas):
    recorded = {}
    class Image:
        def entrypoint(self, *a): return self
        def env(self, *a): return self
    def decorator(name):
        def configure(**kw):
            recorded[name] = kw
            return lambda f: f
        return configure
    fake = SimpleNamespace(
        Image=SimpleNamespace(from_registry=lambda *a, **kw: Image()),
        Volume=SimpleNamespace(from_name=lambda *a, **kw: object()),
        Secret=SimpleNamespace(from_name=lambda *a, **kw: object()),
        App=lambda *a: SimpleNamespace(function=decorator('function')),
        concurrent=decorator('concurrent'),
        web_server=lambda *a, **kw: lambda f:f)
    monkeypatch.setitem(sys.modules, 'modal', fake)
    monkeypatch.setenv('CUA_REPLICAS', str(replicas))
    monkeypatch.setenv('CUA_GPU', 'L40S')
    runpy.run_path('modal_app/vllm_server.py')
    return recorded


def test_two_replicas_are_bounded_and_accept_eight_calls_each(monkeypatch):
    settings = deployment(monkeypatch, 2)
    assert settings['function']['min_containers'] == settings['function']['max_containers'] == 2
    assert settings['function']['gpu'] == 'L40S'
    assert settings['concurrent']['max_inputs'] == 8


def test_default_deployment_still_scales_to_zero(monkeypatch):
    settings = deployment(monkeypatch, 1)
    assert settings['function']['min_containers'] == 0
    assert settings['function']['max_containers'] == 1
    assert settings['concurrent']['max_inputs'] == 256


def test_more_than_two_replicas_rejected(monkeypatch):
    with pytest.raises(ValueError, match='1 or 2'):
        deployment(monkeypatch, 3)


def test_inference_launch_body_is_unchanged():
    source = ast.parse(Path('modal_app/vllm_server.py').read_text())
    serve = next(n for n in source.body if isinstance(n,ast.FunctionDef) and n.name=='serve')
    digest = hashlib.sha256(ast.dump(ast.Module(body=serve.body,type_ignores=[])).encode()).hexdigest()
    assert digest == 'bf5a40f6df26eeceecd3b957efbeb5a505db1b1d6ae9e8c37213c96ba75cc296'


def test_sixteen_workers_skip_completed_and_share_one_queue(tmp_path, monkeypatch):
    from harness.runner import Runner, build_parser
    tasks = tmp_path/'tasks.json'
    tasks.write_text(json.dumps({'tasks':[{'task':str(i),'domain':'fake'} for i in range(20)]}))
    args = build_parser().parse_args(['--agent','stub','--run','resume','--env','fake',
        '--tasks',str(tasks),'--out',str(tmp_path),'--ondemand','16','--stagger','0'])
    runner = Runner(args)
    for i in range(5):
        path=runner.out/str(i)/'r1';path.mkdir(parents=True)
        (path/'result.json').write_text('{}')
    received=[]
    import queue
    def worker(*args):
        while True:
            try: item=runner.q.get_nowait()
            except queue.Empty: return
            with runner.lock: received.append(item.task)
    monkeypatch.setattr(runner,'worker',worker)
    runner.run()
    assert len(received)==len(set(received))==15
    assert set(received)=={str(i) for i in range(5,20)}
