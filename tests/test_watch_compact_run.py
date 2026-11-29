"""Final evidence survives a racing/idempotent GPU stop response."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import watch_compact_run as watcher


@pytest.mark.parametrize('stop_code', [0, 1])
def test_final_fetch_occurs_even_when_gpu_stop_returns_nonzero(monkeypatch, stop_code):
    fetched = []
    monkeypatch.setattr(sys, 'argv', ['watch_compact_run.py', 'test-run'])
    monkeypatch.setitem(sys.modules, 'controller', SimpleNamespace(state=lambda: {'ip': 'test-host'}))
    monkeypatch.setattr(watcher, 'inspect_run', lambda *a: dict(seen=True, alive=False, finished=True, scored=24))
    monkeypatch.setattr(watcher, 'fetch_compact', lambda *a: fetched.append(a[-1]))
    monkeypatch.setattr(watcher, 'stop_app', lambda *a: stop_code == 0)
    assert watcher.main() == stop_code
    assert fetched == ['test-run']


@pytest.mark.parametrize('delay', [None, 180])
def test_controller_shutdown_waits_until_after_cleanup(monkeypatch, delay):
    import os
    import runpy
    import subprocess
    import time
    events = []
    monkeypatch.setattr(os, 'geteuid', lambda: 1000)
    argv = ['watch_pilot.py', 'offline-nonexistent-run']
    if delay is not None:
        argv += ['--shutdown-delay', str(delay)]
    monkeypatch.setattr(sys, 'argv', argv)
    def fake_run(command, **kwargs):
        events.append(command)
        return SimpleNamespace(returncode=1 if command[0] == 'tmux' else 0)
    monkeypatch.setattr(subprocess, 'run', fake_run)
    monkeypatch.setattr(time, 'sleep', lambda seconds: events.append(('sleep', seconds)))
    runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/watch_pilot.py'))
    assert 'stop_pilot.py' in events[1][1]
    if delay is None:
        assert len(events) == 2
    else:
        assert events[2:] == [('sleep', 180), ['sudo', 'shutdown', '-h', 'now']]


def test_controller_stays_available_when_cleanup_fails(monkeypatch):
    import os
    import runpy
    import subprocess
    import time
    events = []
    monkeypatch.setattr(os, 'geteuid', lambda: 1000)
    monkeypatch.setattr(sys, 'argv', ['watch_pilot.py', 'offline-nonexistent-run', '--shutdown-delay', '180'])
    def fail_cleanup(command, **kwargs):
        events.append(command)
        if command[0] != 'tmux':
            raise subprocess.CalledProcessError(1, command)
        return SimpleNamespace(returncode=1)
    monkeypatch.setattr(subprocess, 'run', fail_cleanup)
    monkeypatch.setattr(time, 'sleep', lambda seconds: events.append(('sleep', seconds)))
    with pytest.raises(subprocess.CalledProcessError):
        runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/watch_pilot.py'))
    assert len(events) == 2  # independent backstop still applies; no early shutdown here


@pytest.mark.parametrize('complete', [False, True])
def test_recovery_mode_only_powers_off_after_full_coverage(monkeypatch, complete):
    import os
    import runpy
    import subprocess
    import time
    import run_completion
    events = []
    monkeypatch.setattr(os, 'geteuid', lambda: 1000)
    monkeypatch.setattr(sys, 'argv', ['watch_pilot.py', 'offline-nonexistent-run',
        '--shutdown-delay', '180', '--keep-controller-on-incomplete'])
    monkeypatch.setattr(run_completion, 'all_attempts_recorded', lambda path: complete)
    def fake_run(command, **kwargs):
        events.append(command)
        return SimpleNamespace(returncode=1 if command[0] == 'tmux' else 0)
    monkeypatch.setattr(subprocess, 'run', fake_run)
    monkeypatch.setattr(time, 'sleep', lambda seconds: events.append(('sleep', seconds)))
    runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/watch_pilot.py'))
    assert ('sudo' in events[-1]) is complete
    assert len(events) == (4 if complete else 2)
