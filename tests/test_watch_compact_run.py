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
    monkeypatch.setattr(watcher.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=stop_code))
    assert watcher.main() == stop_code
    assert fetched == ['test-run']
