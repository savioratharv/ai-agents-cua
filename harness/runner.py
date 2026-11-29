"""Run OSWorld tasks with one agent on many VMs at once (G1 and later gates).

Episode timing matches the earlier runs (OSWorld's lib_run_single): reset, wait 60 s, then per step
predict -> execute each action with a 5 s pause, at most --max-steps model calls (default 30); then settle 20 s and run
OSWorld's env.evaluate().

One worker thread per VM slot; slots are on-demand or spot. Attempts come from one queue, longest tasks
first (by the earlier runs' step counts). Failures are sorted by where they happen:
  - VOID, re-queued (up to 3 tries): the VM (launch, reset, lost connection, spot reclaim) or the model
    server being unavailable. Never scored as 0.
  - capacity errors (vCPU limit, no spot capacity): wait and retry, not counted as a try.
  - agent_error / eval_error: a bug in our agent code or an exception in OSWorld's checker. Recorded once
    with that status, not re-run, so neither model gets extra tries.
A run stops after --max-consecutive-voids voids in a row. Results: <out>/<run>/<task>/r<k>/{result.json,
traj.jsonl, step_*.png} and <out>/<run>/summary.jsonl. Attempts with result.json are skipped (resume).

    python -m harness.runner --agent holo --run g1-holo --repeats 2 --ondemand 14 --spot 23
    python -m harness.runner --agent stub --env fake --run test --ondemand 2 --spot 1     # offline
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import queue
import random
import signal as _signal
import sys
import threading
import time
import traceback
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / "OSWorld"))

from harness.llm import CallLog, ModelUnavailable, make_client  # noqa: E402

log = logging.getLogger("runner")
MAX_TRIES = 3
CAPACITY_CODES = ("VcpuLimitExceeded", "InsufficientInstanceCapacity", "MaxSpotInstanceCountExceeded",
                  "InsufficientCapacity", "SpotMaxPriceTooLow", "RequestLimitExceeded")


@dataclass
class Attempt:
    task: str
    domain: str
    repeat: int
    prior_steps: int = 0
    tries: int = 0
    arm: str = ""

    @property
    def tag(self) -> str:
        return f"{self.arm}-r{self.repeat}" if self.arm else f"r{self.repeat}"


class StageError(Exception):
    def __init__(self, stage: str, error: BaseException):
        super().__init__(f"{stage}: {type(error).__name__}: {error}")
        self.stage, self.error = stage, error


def is_capacity_error(error: BaseException) -> bool:
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if any(code in str(error) for code in CAPACITY_CODES):
            return True
        error = getattr(error, "error", None) or error.__cause__ or error.__context__
    return False


def load_attempts(tasks_file: Path, repeats: int, limit: int | None, only: list[str] | None,
                  arms: list[str] | None = None) -> list[Attempt]:
    spec = json.loads(tasks_file.read_text())
    out = []
    for item in spec["tasks"][:limit] if limit else spec["tasks"]:
        if only and not any(item["task"].startswith(p) for p in only):
            continue
        steps = max(item.get("prior_native", {}).get("steps") or 0, item.get("prior_recall", {}).get("steps") or 0,
                    item.get("prior_steps") or 0)
        reps = item.get("repeats") or range(1, repeats + 1)  # a task may name its own repeats
        out += [Attempt(item["task"], item["domain"], r, steps, arm=arm)
                for r in reps for arm in (arms or [""])]
    return sorted(out, key=lambda a: (-a.prior_steps, a.task, a.repeat, a.arm))


def seed_of(run: str, a: Attempt) -> int:
    """Seeded by run name, task and repeat. Router runs pass --seed-key so every arm of a (task, repeat)
    shares Holo's sampling seeds, and arms agree until their first intervention."""
    return int(hashlib.sha256(f"{run}/{a.task}/{a.repeat}".encode()).hexdigest()[:8], 16)


def wait_for_model(base_url: str, api_key: str, timeout_s: float = 1800) -> None:
    """Block until the vLLM server answers /models (a Modal cold start takes minutes)."""
    t0 = time.time()
    while True:
        try:
            req = urllib.request.Request(base_url.rstrip("/") + "/models", headers={"Authorization": f"Bearer {api_key}"})
            with urllib.request.urlopen(req, timeout=30) as r:
                if r.status == 200:
                    log.info("model server ready after %.0f s: %s", time.time() - t0, json.load(r)["data"][0]["id"])
                    return
        except Exception as error:  # noqa: BLE001
            if time.time() - t0 > timeout_s:
                raise RuntimeError(f"model server not ready after {timeout_s:.0f} s: {error}") from error
        time.sleep(15)


class Runner:
    def __init__(self, args):
        self.args = args
        self.out = Path(args.out) / args.run
        self.examples = Path(args.examples)
        self.q: queue.Queue[Attempt] = queue.Queue()
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.envs: dict[int, object] = {}
        self.counts = {"done": 0, "void": 0, "capacity_wait": 0, "agent_error": 0, "eval_error": 0, "gave_up": 0}
        self.consecutive_voids = 0

    # -- setup ---------------------------------------------------------------------------------
    def make_env(self, slot: int):
        if self.args.env == "fake":
            from harness.offline import FakeEnv
            if not hasattr(self, "_fake_fail"):
                self._fake_fail = set(self.args.fake_fail_on or [])  # shared: each listed task fails once
            return FakeEnv(fail_on=self._fake_fail)
        from desktop_env.desktop_env import DesktopEnv
        from desktop_env.providers.aws.manager import IMAGE_ID_MAP
        return DesktopEnv(provider_name="aws", region=self.args.region,
                          snapshot_name=IMAGE_ID_MAP[self.args.region][(1920, 1080)],
                          action_space="pyautogui", screen_size=(1920, 1080), headless=True, os_type="Ubuntu",
                          require_a11y_tree=False, enable_proxy=False,
                          # OSWorld's AWS image uses this sudo password (README); "password" is for local VMs.
                          client_password="osworld-public-evaluation",
                          # No video recording, so skip updating the guest's recorder at every reset.
                          recording_update="off",
                          cache_dir=str(ROOT / "cache" / self.args.run / f"slot{slot}"))

    def make_agent(self, calls: CallLog, seed: int, arm: str = ""):
        kind = self.args.agent
        if kind == "router" and arm in ("dev_vote", "dev_done"):
            from harness import dev_continuation as frozen
            voting = arm == "dev_vote"
            opus = frozen.voting_opus if voting else frozen.done_opus
            Holo = frozen.VotingHolo if voting else frozen.DoneHolo
            holo = Holo(make_client(self.args.base_url), calls, model=self.args.model or "holo",
                        **({'vote': 5} if voting else {}))
            holo.seed = seed
            Advisor = frozen.VotingAdvisor if voting else frozen.done_router.Advisor
            advisor = Advisor(opus.make_client(), calls, effort=self.args.effort or "medium")
            if voting:
                return frozen.CachedVotingContinuation(holo, advisor, "plan_stall_vote", seed=seed,
                    max_steps=self.args.max_steps, plan_dir=self.out / "voting_plans")
            return frozen.done_router.Router(holo, advisor, "plan_stall_check", seed=seed,
                max_steps=self.args.max_steps,
                make_opus=lambda n: opus.OpusAgent(opus.make_client(), calls, effort=self.args.effort, max_steps=n))
        if kind == "router" and arm in ("vote_recovery", "vote_recovery_cache", "vote_recovery_guard", "vote_workflow_guard", "vote_stall_control"):
            from harness.contingency_plan import HoloAgent, Advisor, opus
            from harness.demand_recovery import RecoveryRouter
            holo = HoloAgent(make_client(self.args.base_url), calls, model=self.args.model or "holo", vote=5)
            holo.seed = seed
            advisor = Advisor(opus.make_client(), calls, effort=self.args.effort or "medium")
            from harness.workflow_recovery import WorkflowRecoveryRouter
            router_cls = WorkflowRecoveryRouter if arm == "vote_workflow_guard" else RecoveryRouter
            return router_cls(holo, advisor, "plan_stall_vote", seed=seed,
                                  max_steps=self.args.max_steps, cache_recovery=arm.endswith("_cache"),
                                  stall_mode={"vote_recovery_guard": "guarded", "vote_workflow_guard": "guarded", "vote_stall_control": "baseline"}.get(arm, "original"),
                                  shared_plan_dir=str(self.out / "recovery_plans"))
        if kind == "router" and arm in ("vote_control", "vote_contingency"):
            from harness.contingency_plan import HoloAgent, Advisor, ContingencyRouter, opus
            holo = HoloAgent(make_client(self.args.base_url), calls, model=self.args.model or "holo", vote=5)
            holo.seed = seed
            advisor = Advisor(opus.make_client(), calls, effort=self.args.effort or "medium")
            return ContingencyRouter(holo, advisor, "plan_stall_vote", seed=seed,
                                     max_steps=self.args.max_steps, recovery=arm == "vote_contingency")
        if kind == "router" and arm.startswith("anirudh_"):
            from harness.anirudh_additive import CheckedHolo, AdditiveRouter, Advisor, opus
            holo = CheckedHolo(make_client(self.args.base_url), calls, model=self.args.model or "holo",
                               checks=arm != "anirudh_control")
            holo.seed = seed
            advisor = Advisor(opus.make_client(), calls, effort=self.args.effort or "medium")
            make_opus = lambda n: opus.OpusAgent(opus.make_client(), calls, effort=self.args.effort, max_steps=n)
            return AdditiveRouter(holo, advisor, "plan_stall_check", seed=seed,
                                  checkpoint_advice=arm == "anirudh_checkpoint_context",
                                  max_steps=self.args.max_steps, make_opus=make_opus,
                                  shared_plan_dir=str(self.out / "anirudh_plans") if self.args.shared_checkpoint_plan else None)
        if kind == "router":
            from harness.holo_agent import HoloAgent
            from harness.opus_agent import make_client as make_opus_client
            from harness.router import Advisor, Router
            holo = HoloAgent(make_client(self.args.base_url), calls, model=self.args.model or "holo")
            holo.seed = seed
            advisor = Advisor(make_opus_client(), calls, effort=self.args.effort or "medium") if arm != "base" else None
            if arm in ("simple_probe", "simple_probe_vote", "simple_probe_combo", "simple_probe_focus"):
                holo.vote = 5 if arm in ("simple_probe_vote", "simple_probe_focus") else 1
                if arm == "simple_probe_combo":
                    holo.candidate_policy = {name: True for name in self.args.candidate_policy}
                from harness.simple_probe import SimpleProbe
                cache = str(self.out / "simple_plan_cache") if self.args.shared_checkpoint_plan else None
                return SimpleProbe(holo, advisor, seed=seed, max_steps=self.args.max_steps, shared_plan_dir=cache, focus_check=arm == "simple_probe_focus")
            if arm == "scoped_guard":
                from harness.scoped_guard import ScopedGuard
                return ScopedGuard(holo, advisor, seed=seed, max_steps=self.args.max_steps)
            if arm == "transition_guard":
                from harness.transition_guard import TransitionGuard
                return TransitionGuard(holo, advisor, seed=seed, max_steps=self.args.max_steps)
            if arm in ("paired_stall", "paired_check"):
                from harness.paired_comparator import PairedComparator
                from harness.opus_agent import OpusAgent
                make_opus = (lambda n: OpusAgent(make_opus_client(), calls,
                             effort=self.args.effort, max_steps=n)) if arm == "paired_check" else None
                return PairedComparator(holo, advisor,
                    "plan_stall_check" if arm == "paired_check" else "plan_stall",
                    seed=seed, max_steps=self.args.max_steps, make_opus=make_opus,
                    shared_plan_dir=str(self.out / "shared_plans"))
            if arm in ("contract_control", "contract_evidence"):
                from harness.contract_router import ContractRouter
                return ContractRouter(holo, advisor, seed=seed, evidence=arm == "contract_evidence",
                                      max_steps=self.args.max_steps,
                                      shared_plan_dir=str(self.out / "shared_plans"))
            return Router(holo, advisor, arm, seed=seed, p_random=self.args.p_random,
                          max_steps=self.args.max_steps,
                          shared_plan_dir=str(self.out / "shared_plans") if self.args.shared_checkpoint_plan else None)
        if kind == "stub":
            from harness.offline import StubAgent
            return StubAgent()
        if kind not in ("opus", "router"):
            client = make_client(self.args.base_url)
        if kind == "holo":
            from harness.holo_agent import HoloAgent
            agent = HoloAgent(client, calls, model=self.args.model or "holo")
            agent.seed = seed
            return agent
        if kind == "opus":
            from harness.opus_agent import OpusAgent, make_client as make_opus_client
            agent = OpusAgent(make_opus_client(), calls, effort=self.args.effort)
            agent.seed = seed
            return agent
        if kind == "uimate":
            from harness.uimate import make_uimate_agent
            agent = make_uimate_agent(client, calls, model=self.args.model or "UI_Mate")
            agent.reset(logging.getLogger("uimate"))
            agent.transport.seed, agent.transport.turn = seed, 0
            return agent
        raise ValueError(kind)

    # -- one episode ---------------------------------------------------------------------------
    def episode(self, env, a: Attempt, slot: int, info_out: dict) -> dict:
        d = self.out / a.task / a.tag
        d.mkdir(parents=True, exist_ok=True)
        (d / "traj.jsonl").unlink(missing_ok=True)
        config = json.loads((self.examples / "examples" / a.domain / f"{a.task}.json").read_text())
        calls = CallLog()
        agent = self.make_agent(calls, seed_of(self.args.seed_key or self.args.run, a), a.arm)
        t0 = time.time()
        try:
            env.reset(task_config=config)
            t_reset = time.time()
            time.sleep(self.args.wait_after_reset)
            obs = env._get_obs()
            if not obs or not obs.get("screenshot"):
                raise ConnectionError("no screenshot after reset")
        except BaseException as error:
            raise StageError("env", error) from error
        if a.arm in ("contract_control", "contract_evidence"):
            from harness.document_contract import DocumentProbe
            agent.probe = DocumentProbe(env.controller.http_server)
        (d / "step_0.png").write_bytes(obs["screenshot"])
        steps, done, last = 0, False, None
        while not done and steps < self.args.max_steps + getattr(agent, "extra_steps", 0) and not self.stop.is_set():
            ts = time.time()
            try:
                response, actions = agent.predict(config["instruction"], obs)
            except ModelUnavailable as error:
                raise StageError("model", error) from error
            except BaseException as error:
                # A paid planning call may succeed before parsing fails, before any trajectory row exists.
                (d / "agent_error.json").write_text(json.dumps({
                    "error": str(error), "calls": calls.take(),
                    "router": getattr(agent, "stats", {}), "events": getattr(agent, "events", []),
                    "plan": getattr(agent, "plan", "")}, default=str))
                raise StageError("agent", error) from error
            t_model = time.time() - ts
            steps += 1
            info_out["steps"] = steps
            for i, action in enumerate(actions):
                try:
                    obs, _reward, done, info = env.step(action, self.args.pause)
                    if not obs or not obs.get("screenshot"):
                        raise ConnectionError(f"no screenshot after step {steps}")
                except BaseException as error:
                    raise StageError("env", error) from error
                last = action
                (d / f"step_{steps}_{i}.png").write_bytes(obs["screenshot"])
                with open(d / "traj.jsonl", "a") as f:
                    f.write(json.dumps({"step": steps, "i": i, "action": action, "response": response if i == 0 else None,
                                        "done": done, "model_s": round(t_model, 3) if i == 0 else None,
                                        "step_s": round(time.time() - ts, 3), "calls": calls.take() if i == 0 else [],
                                        "info": info}, default=str) + "\n")
                if done:
                    break
        if self.stop.is_set():
            raise StageError("env", InterruptedError("run stopped"))
        t_steps = time.time()
        time.sleep(self.args.settle)
        # Evaluation can fail after paid execution; retain its accounting in the error row.
        if hasattr(agent, "stats"):
            info_out["router"] = dict(agent.stats)
        try:
            score = env.evaluate()
        except BaseException as error:
            # A checker that can't fetch its files (rate limit, network) is infrastructure: void, re-run.
            infra = isinstance(error, (ConnectionError, TimeoutError)) or any(
                k in str(error) for k in ("429", "Too Many Requests", "timed out", "Connection", "502", "503"))
            raise StageError("env" if infra else "eval", error) from error
        t_end = time.time()
        return {"task": a.task, "domain": a.domain, "repeat": a.repeat, "agent": self.args.agent, "run": self.args.run,
                "arm": a.arm, **({"router": agent.stats} if hasattr(agent, "stats") else {}),
                "score": float(score), "steps": steps, "status": "done",
                "end": "DONE" if last == "DONE" else "FAIL" if last == "FAIL" else "cap" if steps >= self.args.max_steps else "other",
                "parse_failures": getattr(agent, "parse_failures", None), "slot": slot, "tries": a.tries + 1,
                "reset_s": round(t_reset - t0, 1), "steps_s": round(t_steps - t_reset - self.args.wait_after_reset, 1),
                "eval_s": round(t_end - t_steps - self.args.settle, 1), "total_s": round(t_end - t0, 1)}

    # -- bookkeeping -----------------------------------------------------------------------------
    def record(self, a: Attempt, result: dict) -> None:
        d = self.out / a.task / a.tag
        d.mkdir(parents=True, exist_ok=True)
        (d / "result.json").write_text(json.dumps(result, indent=1))
        with self.lock:
            with open(self.out / "summary.jsonl", "a") as f:
                f.write(json.dumps(result) + "\n")

    def note_void(self, a: Attempt, slot: int, market: str, stage: str, error: BaseException, capacity: bool) -> None:
        with self.lock:
            self.counts["capacity_wait" if capacity else "void"] += 1
            if not capacity:
                self.consecutive_voids += 1
                if self.consecutive_voids >= self.args.max_consecutive_voids and not self.stop.is_set():
                    log.error("%d voids in a row: stopping the run", self.consecutive_voids)
                    self.stop.set()
            with open(self.out / "voids.jsonl", "a") as f:
                f.write(json.dumps({**asdict(a), "slot": slot, "market": market, "stage": stage, "capacity": capacity,
                                    "reason": f"{type(error).__name__}: {error}"[:500],
                                    "trace": traceback.format_exc()[-2000:], "time": time.time()}) + "\n")

    # -- workers -------------------------------------------------------------------------------
    def worker(self, slot: int, market: str) -> None:
        try:
            self._worker(slot, market)
        except BaseException:  # noqa: BLE001
            log.critical("slot %d worker crashed:\n%s", slot, traceback.format_exc())

    def _worker(self, slot: int, market: str) -> None:
        if self.args.env == "aws":
            from harness import aws_spot
            aws_spot.set_market(market)
        env = None
        while not self.stop.is_set():
            try:
                a = self.q.get_nowait()
            except queue.Empty:
                break
            info: dict = {}
            try:
                if env is None:
                    try:
                        env = self.make_env(slot)
                    except BaseException as error:
                        raise StageError("env", error) from error
                    self.envs[slot] = env
                result = self.episode(env, a, slot, info)
                self.record(a, result)
                with self.lock:
                    self.counts["done"] += 1
                    self.consecutive_voids = 0
                log.info("slot %d %s %s score=%.1f steps=%d end=%s (%s)", slot, a.task[:8], a.tag,
                         result["score"], result["steps"], result["end"], market)
            except StageError as error:
                if error.stage in ("agent", "eval"):
                    status = f"{error.stage}_error"
                    self.record(a, {"task": a.task, "domain": a.domain, "repeat": a.repeat, "agent": self.args.agent,
                                    "run": self.args.run, "arm": a.arm, "score": None, "steps": info.get("steps", 0),
                                    "status": status, "error": str(error)[:500], "slot": slot,
                                    **({"router": info["router"]} if "router" in info else {})})
                    with self.lock:
                        self.counts[status] += 1
                    log.error("slot %d %s r%d %s: %s", slot, a.task[:8], a.repeat, status, str(error)[:300])
                    continue
                capacity = is_capacity_error(error.error)
                if error.stage == "model" and "budget_exceeded" in str(error.error).lower():
                    # A provider spending cap is permanent until quota is restored.
                    # Preserve the interrupted attempt, but don't requeue paid work.
                    log.error("Provider API budget exhausted; stopping all dispatch")
                    self.stop.set()
                self.note_void(a, slot, market, error.stage, error.error, capacity)
                log.warning("slot %d %s r%d %s (%s): %s", slot, a.task[:8], a.repeat,
                            "CAPACITY WAIT" if capacity else "VOID", market, str(error)[:200])
                if env is not None:
                    try:
                        env.close()
                    except Exception:  # noqa: BLE001
                        pass
                    env = None
                    self.envs.pop(slot, None)
                if not capacity:
                    a.tries += 1
                if a.tries < MAX_TRIES and not self.stop.is_set():
                    self.q.put(a)
                    time.sleep(self.args.capacity_backoff if capacity else min(self.args.void_backoff * a.tries, 120))
                else:
                    with self.lock:
                        self.counts["gave_up"] += 1
        if env is not None:
            try:
                env.close()
            except Exception:  # noqa: BLE001
                pass
            self.envs.pop(slot, None)

    def run(self) -> None:
        prior = getattr(self.args, "prior_api_usd", 0.0)
        if not 0 <= prior < self.args.budget_usd:
            raise ValueError("Prior API spend must be nonnegative and below the cumulative budget")
        if self.args.agent in ("opus", "router"):
            from harness.opus_agent import SPEND, _spend_lock
            with _spend_lock:
                SPEND["usd"] = max(SPEND["usd"], prior)
        self.out.mkdir(parents=True, exist_ok=True)
        attempts = load_attempts(Path(self.args.tasks), self.args.repeats, self.args.task_limit, self.args.only,
                                 self.args.arms)
        todo = [a for a in attempts if not (self.out / a.task / a.tag / "result.json").exists()]
        if self.args.queue_seed is not None:
            random.Random(self.args.queue_seed).shuffle(todo)
        for a in todo:
            self.q.put(a)
        slots = [("on-demand", i) for i in range(self.args.ondemand)] + \
                [("spot", self.args.ondemand + i) for i in range(self.args.spot)]
        slots = slots[:max(1, len(todo))]
        (self.out / "run.json").write_text(json.dumps({**vars(self.args), "attempts": len(attempts),
                                                       "todo": len(todo), "started": time.time()}, indent=1))
        log.info("%d attempts (%d to do) on %d slots", len(attempts), len(todo), len(slots))
        if todo and self.args.agent in ("holo", "uimate", "router"):
            wait_for_model(self.args.base_url or os.environ["VLLM_BASE_URL"], os.environ["VLLM_API_KEY"])
        threads = []
        try:
            for market, slot in slots:
                t = threading.Thread(target=self.worker, args=(slot, market), name=f"slot{slot}", daemon=True)
                t.start()
                threads.append(t)
                time.sleep(self.args.stagger)
            stopped_at = None
            while any(t.is_alive() for t in threads):
                time.sleep(1)
                if self.args.agent in ("opus", "router") and not self.stop.is_set():
                    from harness.opus_agent import SPEND
                    if SPEND["usd"] > self.args.budget_usd:
                        log.warning("Opus spend $%.2f passed the $%.0f budget; stopping", SPEND["usd"], self.args.budget_usd)
                        self.stop.set()
                if self.stop.is_set():
                    stopped_at = stopped_at or time.time()
                    if time.time() - stopped_at > self.args.stop_grace:
                        log.warning("workers still busy %.0f s after stop; terminating the run's VMs", self.args.stop_grace)
                        break
        except KeyboardInterrupt:
            log.warning("stopping: waiting for workers, then terminating this run's VMs")
            self.stop.set()
            for t in threads:
                t.join(timeout=60)
        finally:
            if self.args.env == "aws":
                from harness import aws_spot
                left = aws_spot.terminate_run(self.args.run, profile=self.args.profile, region=self.args.region)
                if left:
                    log.warning("terminated %d leftover instances: %s", len(left), left)
        if self.args.agent in ("opus", "router"):
            from harness.opus_agent import SPEND
            log.info("Opus spend: $%.2f over %d calls", SPEND["usd"], SPEND["calls"])
        log.info("finished: %s", self.counts)


def patch_signal_for_threads() -> None:
    """OSWorld's AWS allocator installs SIGINT/SIGTERM handlers, which Python allows only on the main
    thread. In worker threads those calls become no-ops; the run cleans up its VMs by tag instead."""
    from desktop_env.providers.aws import manager

    class _ThreadSafeSignal:
        def __getattr__(self, name):
            return getattr(_signal, name)

        @staticmethod
        def signal(sig, handler):
            if threading.current_thread() is threading.main_thread():
                return _signal.signal(sig, handler)
            return _signal.getsignal(sig)

    manager.signal = _ThreadSafeSignal()


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", choices=["holo", "uimate", "opus", "router", "stub"], required=True)
    ap.add_argument("--arms", nargs="*", help="router: arms to interleave in one queue (harness.router.ARMS)")
    ap.add_argument("--shared-checkpoint-plan", action="store_true", help="paired arms share one Opus plan with observable checkpoints")
    ap.add_argument("--candidate-policy", nargs="+", choices=["subgoal", "diverse", "adaptive", "strict", "inspect"], default=["adaptive"])
    ap.add_argument("--p-random", type=float, default=0.0, help="router arm 'random': advice probability per step")
    ap.add_argument("--queue-seed", type=int, help="shuffle the attempt queue reproducibly")
    ap.add_argument("--seed-key", help="seed Holo by this key instead of the run name (pairs arms across runs)")
    ap.add_argument("--effort", choices=["low", "medium", "high"], help="opus: output_config.effort (default: model default)")
    ap.add_argument("--budget-usd", type=float, default=100.0, help="opus: stop the run once spend passes this")
    ap.add_argument("--prior-api-usd", type=float, default=0.0,
                    help="API spend from earlier sessions of this run; included in --budget-usd")
    ap.add_argument("--run", required=True, help="run name; also tags the run's VMs")
    ap.add_argument("--tasks", default=str(ROOT / "tasks" / "g1.json"))
    ap.add_argument("--examples", default=str(ROOT / "OSWorld" / "evaluation_examples"))
    ap.add_argument("--out", default=str(ROOT / "results"))
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--task-limit", type=int)
    ap.add_argument("--only", nargs="*", help="task id prefixes")
    ap.add_argument("--ondemand", type=int, default=1)
    ap.add_argument("--spot", type=int, default=0)
    ap.add_argument("--env", choices=["aws", "fake"], default="aws")
    ap.add_argument("--fake-fail-on", nargs="*", help="fake env: task ids whose first reset fails")
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--profile", default=os.environ.get("AWS_PROFILE"))
    ap.add_argument("--base-url", default=os.environ.get("VLLM_BASE_URL"))
    ap.add_argument("--model")
    ap.add_argument("--max-steps", type=int, default=30)
    ap.add_argument("--pause", type=float, default=5.0)
    ap.add_argument("--wait-after-reset", type=float, default=60.0)
    ap.add_argument("--settle", type=float, default=20.0)
    ap.add_argument("--stagger", type=float, default=2.0, help="seconds between worker starts")
    ap.add_argument("--void-backoff", type=float, default=30.0, help="seconds to wait after a void, times tries")
    ap.add_argument("--capacity-backoff", type=float, default=90.0)
    ap.add_argument("--max-consecutive-voids", type=int, default=10)
    ap.add_argument("--stop-grace", type=float, default=300.0, help="seconds to let workers finish after a stop")
    return ap


def main() -> None:
    args = build_parser().parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(threadName)s %(name)s %(levelname)s %(message)s")
    if args.env == "aws":
        cfg = json.loads((ROOT / "aws" / "config.json").read_text())
        os.environ.setdefault("AWS_REGION", args.region)
        os.environ.setdefault("AWS_SECURITY_GROUP_ID", cfg["vm_security_group"])
        os.environ.setdefault("AWS_SUBNET_ID", cfg["subnets_by_az"][os.environ.get("OSWORLD_AZ", cfg.get("availability_zone", "us-east-1d"))])
        os.environ.setdefault("AWS_SCHEDULER_ROLE_ARN", cfg["scheduler_role_arn"])
        if cfg.get("owner"):
            os.environ["OSWORLD_OWNER"] = cfg["owner"]
        from harness import aws_spot
        aws_spot.install(args.run, profile=args.profile, region=args.region)
        patch_signal_for_threads()
    Runner(args).run()


if __name__ == "__main__":
    main()
