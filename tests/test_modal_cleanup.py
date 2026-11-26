import json
import sys
from pathlib import Path
from types import SimpleNamespace
import subprocess
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import modal_cleanup


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(modal_cleanup.time, "sleep", lambda _: None)


def row(state='stopped', tasks='0', app_id='ap-pilot', description='cua-vllm-holo'):
    return dict(state=state, tasks=tasks, app_id=app_id, description=description)


@pytest.mark.parametrize('stop_result', [0, 1, 'timeout'])
def test_racing_stop_verified_by_state_not_exit_code(monkeypatch, stop_result):
    calls = []
    snapshots = iter([[row('deployed', '1'), row('deployed', '1', 'ap-other', 'other')], [row()]])
    def run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[2] == 'list':
            return SimpleNamespace(stdout=json.dumps(next(snapshots)))
        if stop_result == 'timeout':
            raise subprocess.TimeoutExpired(cmd, 30)
        return SimpleNamespace(returncode=stop_result)
    monkeypatch.setattr(modal_cleanup.subprocess, 'run', run)
    assert modal_cleanup.stop_app('modal', 'cua-vllm-holo')
    assert calls[1] == ['modal', 'app', 'stop', '-y', 'ap-pilot']
    assert len(calls) == 3


@pytest.mark.parametrize('rows,expected', [([row()], True), ([], False),
                                          ([row('deployed','1')], False),
                                          ([row('stopped','1')], False)])
def test_cleanup_requires_verified_zero_tasks(monkeypatch, rows, expected):
    monkeypatch.setattr(modal_cleanup.subprocess, 'run',
        lambda *a, **k: SimpleNamespace(stdout=json.dumps(rows), returncode=0))
    assert modal_cleanup.stop_app('modal', 'cua-vllm-holo') is expected


def test_inventory_failure_is_not_success(monkeypatch):
    def run(*a, **k):
        raise subprocess.TimeoutExpired('modal', 30)
    monkeypatch.setattr(modal_cleanup.subprocess, 'run', run)
    assert not modal_cleanup.stop_app('modal', 'cua-vllm-holo')


def test_delayed_state_propagation_is_rechecked(monkeypatch):
    snapshots=iter([[row('deployed','1')],[row('deployed','1')],[row()]])
    def run(cmd,**kwargs):
        return SimpleNamespace(stdout=json.dumps(next(snapshots)) if cmd[2]=='list' else '',returncode=0)
    monkeypatch.setattr(modal_cleanup.subprocess,'run',run)
    assert modal_cleanup.stop_app('modal','cua-vllm-holo')
