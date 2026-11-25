"""Paid execution must remain accounted for when the evaluator crashes."""
import json

from harness.offline import FakeEnv
from harness.runner import Attempt, Runner, build_parser


def test_evaluator_failure_keeps_router_cost_in_summary(tmp_path, monkeypatch):
    examples = tmp_path / "examples" / "fake"
    examples.mkdir(parents=True)
    (examples / "task.json").write_text(json.dumps({"id": "task", "instruction": "Do the task"}))
    args = build_parser().parse_args([
        "--agent", "stub", "--run", "accounting", "--out", str(tmp_path / "out"),
        "--examples", str(tmp_path), "--env", "fake", "--pause", "0",
        "--wait-after-reset", "0", "--settle", "0"])
    runner = Runner(args)
    runner.out.mkdir(parents=True)

    class PaidAgent:
        stats = {"opus_usd": 0.0, "opus_calls": 0}

        def predict(self, instruction, obs):
            self.stats = {"opus_usd": 0.125, "opus_calls": 2}
            return "paid actions completed", ["DONE"]

    monkeypatch.setattr(runner, "make_agent", lambda *args: PaidAgent())
    monkeypatch.setattr(FakeEnv, "evaluate", lambda self: (_ for _ in ()).throw(
        RuntimeError("Postconfig setup failed")))
    runner.q.put(Attempt("task", "fake", 1, arm="holo_checkpoint"))
    runner.worker(0, "on-demand")
    rows = [json.loads(s) for s in (runner.out / "summary.jsonl").read_text().splitlines()]
    assert len(rows) == 1
    assert rows[0]["status"] == "eval_error"
    assert rows[0]["score"] is None
    assert rows[0]["router"] == {"opus_usd": 0.125, "opus_calls": 2}
    assert runner.counts["eval_error"] == 1 and runner.counts["void"] == 0
    assert json.loads((runner.out / "task/holo_checkpoint-r1/result.json").read_text()) == rows[0]


def _watch_module():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("watch_compact", Path(__file__).resolve().parents[1] /
                                                 "scripts/watch_compact_run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_compact_watcher_stops_before_final_fetch(monkeypatch):
    import sys
    from types import SimpleNamespace
    watch = _watch_module()
    monkeypatch.setitem(sys.modules, "controller", SimpleNamespace(state=lambda: {"ip": "example"}))
    monkeypatch.setattr(sys, "argv", ["watch", "run-1"])
    monkeypatch.setattr(watch, "inspect_run", lambda *args: {
        "seen": True, "finished": False, "alive": False, "scored": 7})
    order = []
    monkeypatch.setattr(watch.subprocess, "run", lambda *args, **kwargs: (order.append("stop") or SimpleNamespace(returncode=0)))
    monkeypatch.setattr(watch, "fetch_compact", lambda *args: order.append("fetch"))
    assert watch.main() == 0
    assert order == ["stop", "fetch"]


def test_compact_watcher_does_not_treat_ssh_failure_as_completion(monkeypatch):
    import sys
    from types import SimpleNamespace
    watch = _watch_module()
    monkeypatch.setitem(sys.modules, "controller", SimpleNamespace(state=lambda: {"ip": "example"}))
    monkeypatch.setattr(sys, "argv", ["watch", "run-1", "--max-failures", "1"])
    monkeypatch.setattr(watch, "inspect_run", lambda *args: (_ for _ in ()).throw(OSError("SSH unavailable")))
    monkeypatch.setattr(watch.time, "sleep", lambda _: None)
    monkeypatch.setattr(watch.subprocess, "run", lambda *args, **kwargs: (_ for _ in ()).throw(
        AssertionError("Must not stop GPU on mere connection failure")))
    assert watch.main() == 1
