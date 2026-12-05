# AGENTS.md

Instructions for coding agents (and people) working in this repo. Read [README.md](README.md) first for what the project is and what the experiments found so far.

## The project in brief

- **Setup:**
  - Holo-3.1-9B (served by vLLM on a Modal H100) runs OSWorld tasks on AWS VMs and takes every action.
  - Claude Opus 5.5 helps occasionally as a text-only advisor.
- **What's measured:** how much of the "9B alone" vs "Opus alone" gap that help closes, per dollar and per screenshot sent to the cloud.
- **Gates:** the work moved through gates G0–G4 (README, "Gates"); all are done. G5, the held-out confirmation, was retired on 2026-11-28: runs on the full proxy-free set (`tasks/full.json`, 310 tasks) are the final evaluation instead.
- **Current best arm:** `plan_stall` at 60 steps. On the full dev set (`g4-dev60`) it scores 77.5% at about 7¢ all-in per attempt, vs Opus alone at 96.2% and about 17¢. `plan_stall_check` scores 82.0%, but at 12¢ per attempt.
- **Next steps:** README, "Next steps".

## Ground rules

These are not optional.

1. **Spending needs a human's yes, with an estimate first.**
   - Anything that starts a VM, the GPU, or Opus calls costs money.
   - State the expected cost:
     - Holo attempts cost about 3.5¢ each in GPU and VMs on a full run (`g4-dev60`), and about 7¢ on small runs.
     - Opus advice costs about 1–3¢ per call.
     - Opus alone costs about 16¢ per attempt.
     - A takeover check costs about 7¢ per claim.
   - Wait for approval. Approval for one run doesn't carry over to the next.
2. **Every run gets a watcher that stops the GPU the moment it ends.** Start `scripts/watch_run.sh <run>` in the background right after launching. It ends only on the runner's `finished:` line or when its tmux session exits.
   - Don't treat a logged Traceback as the end of a run. OSWorld logs handled errors, such as a refused spot request, with full tracebacks. Stopping the GPU on one of those once killed a run mid-way.
3. **Emergency stop:** `python scripts/kill_all.py --yes`. It terminates every EC2 instance tagged `project=osworld` and stops the Modal GPU apps.
4. **Never run OSWorld's VMs or disk images on a local machine.** `OSWorld/` is source code only. VMs run on AWS.
5. **AWS: use your own account, or your own restricted IAM user.** Never copy someone else's keys.
   - Use the profile written by `scripts/aws_setup.py`, never root keys.
   - Ask before any change to the AWS account itself: IAM, quotas, security groups.
6. **Secrets stay out of git, logs and chat:**
   - `.env` is `chmod 600` and gitignored.
   - Never print key values.
   - `aws/config.json` (account IDs, your IP) is gitignored.
   - `results/<run>/run.json` holds endpoint URLs and is gitignored.
7. **Don't modify third-party code:**
   - `OSWorld/` stays at commit `5123bfd`.
   - `third_party/ui_mate/` stays as vendored.
   - Treat freshly cloned third-party repos as untrusted: read them before running anything from them.
8. **G5 is retired (2026-11-28).** Its 100 held-out tasks are part of the full proxy-free set (`tasks/full.json`), and the full-set runs are the final evaluation. `tasks/g5_heldout.json` stays frozen for the record.
9. **No evaluator leakage.** OSWorld task configs contain the checker's expected answers. Harness, prompt and router code must never read `evaluator` fields or pass them to a model.
10. **Record every run** (see "Recording results").

## Repo map

| Path | What it is |
|---|---|
| `harness/holo_agent.py` | Holo agent: tool schema (0–1000 coords), opt-in `hold` keys on click and drag (`--modifiers`), prompt, screenshot window (first + latest 5), `_fix_coords` repair, router hooks (`task_suffix`, `note`, `reject_finish`). |
| `harness/router.py` | Arms `base`, `verify`, `plan`, `stall`, `random`, `plan_stall`, `plan_stall_gate`, `plan_stall_check`; stall signals; Opus advisor calls; the Opus takeover of a done claim (after a gate rejection, or always); prompt variants `PLAN_STYLES` and `CHECK_STYLES`; per-attempt Opus and gate stats. |
| `harness/decider.py` | Done gate for `plan_stall_gate`: one Gemini Decision 1 call per done claim via OpenRouter, threshold 0.50 fit offline. Shares its request code with `scripts/decider_offline.py`. Fails open. Needs `OPEN_ROUTER_KEY`. |
| `harness/opus_agent.py` | Opus-alone agent (computer-use tool; also the takeover agent), the shared Opus client, and run-wide Opus spend tracking. |
| `harness/api_agent.py` | A hosted model alone (`--agent api --api-model ...`): Holo's prompt, tools and screenshot window, pointed at an OpenAI-compatible API. Presets with prices in `harness.llm.API_MODELS` (Kimi K3.1 Pro on Fireworks, needs `FIREWORKS_KEY`). |
| `harness/runner.py` | The runner. See `python -m harness.runner --help`. |
| `harness/llm.py`, `harness/aws_spot.py`, `harness/uimate.py`, `harness/offline.py` | vLLM client and output limits; spot launches; UI-Mate wrapper; stubs for tests. |
| `modal_app/vllm_server.py` | vLLM 0.33.0 on one H100. Pinned model revisions; secret `vllm-api-key`; scales to zero after 5 idle minutes. |
| `scripts/controller.py` | AWS controller lifecycle: `up`, `sync`, `setup`, `run`, `status`, `fetch`, `stop`, `down`. |
| `scripts/aws_setup.py` | One-time AWS setup. Dry run by default; `--apply` to create. |
| `scripts/watch_run.sh`, `scripts/kill_all.py` | Run watcher (stops the GPU when a run ends), emergency stop. |
| `scripts/g4_report.py`, `summarize.py`, `signals.py`, `gate_report.py` | Analysis: G4 arm table, G1 per-task table, G2 failure signals, done gate + takeover vs control (paired). |
| `scripts/decider_offline.py` | Offline test of decision models (OpenRouter `/api/alpha/decisions`) on logged runs: `probe`, `done`, `steps`, `report`. Needs `OPEN_ROUTER_KEY`; has a `--max-usd` cap and caches answers in `results/decider/`. |
| `scripts/load_test.py`, `probe.py`, `probe_hold.py` | vLLM load test, single-reply probe, replay probe for the `hold` option. |
| `scripts/sail_kvm_check.py`, `smoke_agent.py` | Historical. Sail KVM check (result: no KVM); OpenGCUA smoke test (needs an OpenGCUA checkout). |
| `tasks/*.json`, `tasks/make_*.py` | Frozen task lists and the seeded scripts that built them. A task item may carry `"repeats": [..]` to run only those repeats. |
| `results/<run>/summary.jsonl` | One line per attempt. Everything else under `results/` stays local: screenshots, trajectories, `run.json`. |

`make_task_lists.py` and `make_g2.py` read earlier private UI-Mate runs (`results_paired*`), which aren't in the repo. Their outputs, `pool.json`, `g1.json`, `g2.json` and `g5_heldout.json`, are committed and frozen. `make_full.py` builds `full.json` from `pool.json`.

## One-time setup

**1. Local environment** (Python 3.12 and [uv](https://docs.astral.sh/uv/)):
```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
git clone https://github.com/xlang-ai/OSWorld.git OSWorld && git -C OSWorld checkout 5123bfd   # source only
cp .env.example .env && chmod 600 .env        # then fill it in (steps 3 and 4)
.venv/bin/python -m pytest tests -q            # offline, no network; reads task configs from OSWorld/
```

**2. AWS:** us-east-1, default VPC. An account admin runs this once:
```bash
uv run --with boto3 python scripts/aws_setup.py           # shows what it would create
uv run --with boto3 python scripts/aws_setup.py --apply   # creates it
```
It creates:
- the `osworld-vm` and `osworld-controller` security groups;
- the EventBridge role that terminates each VM after 180 minutes;
- the managed policy `osworld-runner`: t3.medium/large/xlarge only, us-east-1 only, no IAM write;
- the controller instance role;
- the IAM user `osworld-runner`, saved as AWS profile `[osworld]`;
- the key pair, at `~/.ssh/osworld-controller.pem`;
- `aws/config.json` (see `aws/config.example.json` for its shape).

**Quotas:** 37 VMs at once need about 150 vCPUs. Our account has 64 on-demand vCPUs (quota `L-1216C47A`) and 96 spot vCPUs (`L-34B43A08`). That's why runs use `--ondemand 14 --spot 23`, or 14 + 20 to leave room for VMs still shutting down.

**Sharing one AWS account between people or projects:** the `osworld-runner` policy can terminate any instance in us-east-1. Give each person their own IAM user, with termination scoped to their own tag. A separate AWS account is better still, since vCPU quotas are per account.

**3. Modal:** after `modal token new`:
```bash
.venv/bin/modal secret create vllm-api-key VLLM_API_KEY=<long random string>    # same value as VLLM_API_KEY in .env
CUA_MODEL=holo .venv/bin/modal deploy modal_app/vllm_server.py                  # app cua-vllm-holo
```
- Put the printed URL plus `/v1` into `.env` as `VLLM_BASE_URL`. It looks like `https://<workspace>--cua-vllm-holo-serve.us-east.modal.run/v1`.
- The GPU starts on the first request and stops after 5 idle minutes. The first start downloads about 19 GB of weights into the Modal Volume `cua-hf-cache`.
- To stop it at once: `.venv/bin/modal app stop -y cua-vllm-holo`. The `-y` is required when run non-interactively.

**4. Opus:**
- **CMU AI Gateway:** set `CMU_API_KEY` in `.env`. This is the only path the experiments used.
- **Other endpoints:** `OPUS_BASE_URL`, `OPUS_MODEL` and `OPUS_API_KEY` point the client elsewhere, for example Anthropic's API with model `claude-opus-5-5`. Untested.

## Running an experiment

```bash
python scripts/controller.py up       # start (or reuse) the controller; it terminates itself after --hours (default 8)
python scripts/controller.py sync     # code, tasks, OSWorld source, and VLLM_* / OPUS_* / CMU_API_KEY / OPEN_ROUTER_KEY / FIREWORKS_KEY
python scripts/controller.py setup    # first time on a new controller (~5 min): OSWorld deps + tests
CUA_MODEL=holo .venv/bin/modal deploy modal_app/vllm_server.py    # the runner waits for the model to answer
python scripts/controller.py run -- <runner args>                  # runs in tmux on the controller
scripts/watch_run.sh <run>            # IN THE BACKGROUND: stops the GPU and fetches results when the run ends
python scripts/controller.py status   # log tail + running VMs, any time
python scripts/controller.py down     # when you're done for the day
```
Use the same Python that has boto3, e.g. `.venv/bin/python`.

**The exact runner arguments behind every reported run:**

| Run | Runner arguments (after `controller.py run --`) |
|---|---|
| G0 `vmtest2` | `--agent stub --run vmtest2 --tasks /home/ubuntu/cua/tasks/g1.json --ondemand 6 --spot 4 --stagger 5` |
| G1 `g1-holo-v2` | `--agent holo --run g1-holo-v2 --tasks /home/ubuntu/cua/tasks/g1.json --repeats 2 --ondemand 14 --spot 23 --stagger 3` |
| G1 `g1-uimate` | `--agent uimate --run g1-uimate --tasks /home/ubuntu/cua/tasks/g1.json --repeats 2 --ondemand 14 --spot 23 --stagger 3` (deploy with `CUA_MODEL=uimate` and pass that app's URL as `--base-url`) |
| G2 `g2-holo` | `--agent holo --run g2-holo --tasks /home/ubuntu/cua/tasks/g2.json --repeats 2 --ondemand 14 --spot 23 --stagger 3` |
| G3 `g3-opus` | `--agent opus --run g3-opus --tasks /home/ubuntu/cua/tasks/g3.json --budget-usd 60 --ondemand 14 --spot 23 --stagger 3` (no GPU needed) |
| G4 `g4` | `--agent router --run g4 --tasks /home/ubuntu/cua/tasks/g4.json --arms base verify plan stall --repeats 2 --seed-key g4 --budget-usd 40 --ondemand 14 --spot 23 --stagger 3` |
| `g4-steps60` | `--agent router --run g4-steps60 --tasks /home/ubuntu/cua/tasks/g4_steps60.json --arms plan --seed-key g4 --max-steps 60 --budget-usd 10 --ondemand 14 --stagger 3` |
| `g4-gap60` | `--agent router --run g4-gap60 --tasks /home/ubuntu/cua/tasks/g4_gap.json --arms plan_stall --repeats 2 --seed-key g4 --max-steps 60 --budget-usd 15 --ondemand 14 --spot 20 --stagger 3` |
| `g4-gate60` | `--agent router --run g4-gate60 --tasks /home/ubuntu/cua/tasks/g4_gap.json --arms plan_stall_gate --repeats 2 --seed-key g4 --max-steps 60 --budget-usd 10 --ondemand 14 --spot 20 --stagger 3` (needs `OPEN_ROUTER_KEY`; the runner checks it before starting) |
| `g4-check60` | `--agent router --run g4-check60 --tasks /home/ubuntu/cua/tasks/g4_gap.json --arms plan_stall_check --repeats 2 --seed-key g4 --max-steps 60 --budget-usd 10 --ondemand 14 --spot 20 --stagger 3` |
| `g4-dev60` | `--agent router --run g4-dev60 --tasks /home/ubuntu/cua/tasks/g4.json --arms plan_stall plan_stall_check --repeats 2 --seed-key g4 --max-steps 60 --budget-usd 22 --ondemand 14 --spot 20 --stagger 3` |
| `g4-kimi` | `--agent api --api-model kimi-k3.1-pro --run g4-kimi --tasks /home/ubuntu/cua/tasks/g4.json --seed-key g4 --budget-usd 30 --ondemand 14 --spot 20 --stagger 3` (no GPU; needs `FIREWORKS_KEY`). Superseded: Kimi was asked for 0-1000 coordinates then. |
| `g4-kimi-px` | Same arguments with `--run g4-kimi-px`, after Kimi's preset switched to pixel coordinates. |
| `full-holo60` | `--agent router --arms base --run full-holo60 --tasks /home/ubuntu/cua/tasks/full.json --seed-key g4 --max-steps 60 --ondemand 14 --spot 20 --stagger 3` (Holo alone, one pass over the 310-task full proxy-free set) |

`g1-holo` (superseded) used the same arguments as `g1-holo-v2`, with Holo's `tool_choice` set to `"auto"` in code.

**Key runner flags:**

| Flag | What it does |
|---|---|
| `--arms` | Interleaves router arms in one queue. |
| `--seed-key` | Seeds Holo by (key, task, repeat), so different arms and different runs are paired. Reuse `g4` to compare with G4. |
| `--max-steps` | Model calls per attempt. The Opus advisor prompts state the same number; the Opus-alone prompt still says 30, and the takeover prompt states its own cap. `plan_stall_check` can run up to 4 Opus steps past it, so a claim at the cap still gets checked. |
| `--budget-usd` | Stops the run once model spend passes it: Opus for `opus`/`router`, the hosted model for `api`. |
| `--only <task-id prefixes>` | Runs a subset of tasks. |
| `--modifiers` | Holo's click and drag get a `hold` option (Ctrl/Shift/Alt), and the advisor prompts mention it. Off by default; every run through `g4-dev60` ran without it. |
| `--plan-style short` | Opus's plan prompt asks for the route with the fewest actions (shortcuts, typing blocks of cells at once, the Name Box, one-line terminal commands). Default: the original prompt. |
| `--check-style reopen` | `plan_stall_check`: Opus must inspect the saved result (reopen the file, or read it in a terminal) before answering `ALREADY_COMPLETE`. Default: the `g4-check60` prompt. |
| `--ondemand` / `--spot` | VM slots of each kind. |

**Resume and relaunch:**
- Rerunning the same command skips every attempt that already has a `result.json`.
- Errored attempts (`agent_error`, `eval_error`) also write one. Before relaunching them, delete their `results/<run>/<task>/<arm>-r<k>/` directories on the controller, and drop their rows from `summary.jsonl`.

**Stopping:**
- **One run:** `python scripts/controller.py stop <run>` sends Ctrl-C. The runner terminates its VMs within the grace period.
- **Everything:** `scripts/kill_all.py --yes`.

## Analysis and reporting

- **`results/<run>/summary.jsonl` fields:**
  - `task`, `domain`, `arm`, `repeat`;
  - `score`: 0–1; a few checkers give partial credit, and a pass means score ≥ 1;
  - `steps`, `end` (DONE / FAIL / cap), `status` (done / void / agent_error / eval_error);
  - timings;
  - `router`: Opus calls, dollars, screenshots sent, advice, verifies, triggers.
- **Compare arms on paired (task, repeat) attempts, not raw means.**
  - Report the McNemar p-value, a task-level bootstrap CI, and gap closed = (arm − base) / (Opus − base).
  - Also report Opus calls and dollars per attempt, and screenshots sent.
  - `scripts/g4_report.py <run> [...]` does all of this for runs with a `base` arm.
- **Watch for selection bias.** A task set picked because an arm failed it will look better on any rerun. Say so in the report, or include a same-condition control.
- **Small-sample noise:** with about 40 attempts, a success rate is uncertain by ±7–8 points. Don't claim small gains.

## Recording results

When a run finishes:
1. **Fetch:** the watcher does this.
2. **Analyze, then add a short block to README's "Results":**
   - the run name and task list;
   - the arguments;
   - success with paired comparisons;
   - Opus and GPU/AWS cost;
   - the main failure causes;
   - caveats.
3. **Commit** `results/<run>/summary.jsonl`; `.gitignore` already excludes everything else under `results/`.
4. **New task lists:** write a `tasks/make_<name>.py` with a fixed seed, and commit both the script and its JSON.

## Gotchas we ran into

**Holo:**
- **`tool_choice="required"`.** With `"auto"`, a third of its steps were plain text.
- **Coordinates are integers in 0–1000.** It sometimes writes `x="85, 526"`, `y=[613]` or `"526>"`, which `_fix_coords` repairs. Unrepaired, the step becomes a no-op and Holo copies the bad form.
- **Ctrl/Shift-held clicks are opt-in** (`--modifiers`). Without them, Holo writes "I'll hold Ctrl" and then clicks plainly; a replay probe (`scripts/probe_hold.py`) on two logged multi-select steps had it use `hold` in 7 of 8 samples once the tool offered it, and 0 of 33 on ordinary click steps.
- **It rarely calls `infeasible`.**

**Opus 5.5:**
- **Thinking and effort:** thinking is always on. Effort is set via `output_config`; `budget_tokens` and a forced `tool_choice` both return a 400.
- **Computer-use tool:** the CMU gateway rejects `computer_toolset_20260801`. Use `computer_20251124` with beta `computer-use-2025-11-24`.

**OSWorld on AWS:**
- **VM lifecycle:** a new VM starts on every task reset. Each VM gets a 180-minute terminate schedule named `osworld-ttl-*`; the "schedule already exists" warnings are harmless.
- **VM settings:** password `osworld-public-evaluation`; screen recording off.
- **Excluded tasks:** `30e3e107`'s checker crashes, so it's excluded.

**Hosted models (`--agent api`):**
- **Probe the coordinate convention inside an attempt, not on one screenshot.**
  - Kimi K3.1 Pro gave correct 0-1000 coordinates when probed with a single screenshot. Inside an attempt, with history and several screenshots, it answered in image pixels about half the time.
  - Those clicks missed, so `g4-kimi` mostly measured the mismatch. Kimi's preset now asks for pixels on the 1280x720 image (`pixel_coords`).
- **Cost scales with screenshots per call:** each call carries up to 6 screenshots, about 9k input tokens for Kimi, with little prompt caching.

**Infrastructure:**
- **Spot limit:** `MaxSpotInstanceCountExceeded` and vCPU-limit errors are capacity waits; the runner retries them without counting a try.
- **Model timeouts:** Modal 408s from the model are retried, 8 times with about 5 minutes of backoff in total.
  - In `full-holo60` the endpoint stopped answering for about 2.5 minutes. The old 4 retries, about 75 s, voided all 34 attempts in progress at once, and the runner stopped on its 10-voids-in-a-row rule.
  - Rerunning the same command resumes the run.
- **Resumed runs append to the same log.** `watch_run.sh` reads only from the latest launch's `N attempts (M to do)` line. Before that fix, it matched the previous launch's `finished:` line and stopped the GPU as soon as the run was relaunched.
- **Scheduler permissions:** the restricted IAM user can create, delete and get schedules, but not update or list them.
- **Controller auto-terminate:** before 2026-11-24, `controller.py up` set no auto-terminate, and one controller ran idle for about a day. It now terminates itself after `--hours`; running `up` again re-arms the timer.
