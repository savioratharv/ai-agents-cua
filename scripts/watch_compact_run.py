"""Incrementally fetch compact run evidence; stop GPU promptly on confirmed run exit.

Run locally with the repository venv. Controller-side cleanup remains necessary:
SSH failure is not evidence of run completion. Screenshots never enter this sync.
"""
import argparse
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def safe_name(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
        raise argparse.ArgumentTypeError("use letters, digits, dot, underscore or dash")
    return value


def ssh_base(controller, host):
    command = controller.ssh_cmd(host)
    return command[:1] + ["-o", "ConnectTimeout=8", "-o", "BatchMode=yes"] + command[1:]


def inspect_run(controller, host, run):
    script = (
        "import json,subprocess; from pathlib import Path; "
        f"p=Path('/home/ubuntu/cua/logs/{run}.log'); "
        "s=p.read_text(errors='replace') if p.exists() else ''; "
        f"alive=subprocess.run(['tmux','has-session','-t',{run!r}],capture_output=True).returncode==0; "
        "print(json.dumps({'seen':p.exists(),'alive':alive,"
        "'finished':'runner INFO finished:' in s,"
        "'scored':sum('runner INFO slot ' in l and 'score=' in l for l in s.splitlines())}))"
    )
    result = subprocess.run(ssh_base(controller, host) + ["python3 -c " + shlex.quote(script)],
                            capture_output=True, text=True, timeout=20, check=True)
    return json.loads(result.stdout)


def fetch_compact(controller, host, run):
    if shutil.disk_usage(ROOT).free < 100 * 1024 * 1024:
        print("Warning: less than 100 MiB free locally; syncing only this run's compact evidence.",
              flush=True)
    rsh = shlex.join(ssh_base(controller, host)[:-1])
    target = ROOT / "results" / run
    target.mkdir(parents=True, exist_ok=True)
    common = ["rsync", "-az", "--timeout=30", "-e", rsh]
    subprocess.run(common + ["--include=*/", "--include=*.json", "--include=*.jsonl", "--exclude=*",
                            f"ubuntu@{host}:cua/results/{run}/", str(target) + "/"],
                   timeout=45, check=True, capture_output=True)
    (ROOT / "logs").mkdir(exist_ok=True)
    subprocess.run(common + [f"--include={run}.log", f"--include={run}-watch.log", "--exclude=*",
                            f"ubuntu@{host}:cua/logs/", str(ROOT / "logs") + "/"],
                   timeout=45, check=True, capture_output=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=safe_name)
    parser.add_argument("--app", type=safe_name, default="cua-vllm-holo")
    parser.add_argument("--interval", type=int, default=20)
    parser.add_argument("--max-failures", type=int, default=6)
    args = parser.parse_args()
    if not 1 <= args.interval <= 60 or args.max_failures < 1:
        parser.error("interval must be 1..60 seconds; max-failures must be positive")
    import controller
    host = controller.state()["ip"]
    failures = 0
    while failures < args.max_failures:
        try:
            state = inspect_run(controller, host, args.run)
            ended = state["seen"] and (state["finished"] or not state["alive"])
            if ended:
                # Stop before syncing: a slow download must not keep inference billed.
                stopped = subprocess.run([str(ROOT / ".venv/bin/modal"), "app", "stop", "-y", args.app],
                                         timeout=30, check=False)
                if stopped.returncode:
                    print("GPU stop returned nonzero; preserving final evidence anyway. Verify app state separately.", flush=True)
            fetch_compact(controller, host, args.run)
            failures = 0
            print(f"{state['scored']} scored; compact evidence synced; ended={ended}", flush=True)
            if ended:
                return 1 if stopped.returncode else 0
        except (subprocess.SubprocessError, OSError, ValueError) as error:
            failures += 1
            print(f"Status/sync attempt failed ({failures}/{args.max_failures}): "
                  f"{type(error).__name__}; controller cleanup remains independent", flush=True)
        time.sleep(args.interval)
    print("Cannot confirm final state/fetch. Last successful compact sync is preserved.", flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
