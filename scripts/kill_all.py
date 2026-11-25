"""Emergency stop: terminate every OSWorld EC2 instance (VMs and controller) and stop the Modal GPU apps.

    python scripts/kill_all.py            # show what would be stopped
    python scripts/kill_all.py --yes      # do it
    python scripts/kill_all.py --yes --volumes   # also delete the Modal weight caches (re-download later)
"""

import argparse
import json
import subprocess
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "aws" / "config.json").read_text())
MODAL = str(ROOT / ".venv" / "bin" / "modal")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--volumes", action="store_true")
    args = ap.parse_args()
    ec2 = boto3.session.Session(profile_name=CFG["profile"], region_name=CFG["region"]).client("ec2")
    res = ec2.describe_instances(Filters=[{"Name": "tag:project", "Values": ["osworld"]},
                                          {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}])
    ids = [i["InstanceId"] for r in res["Reservations"] for i in r["Instances"]]
    apps = [a for a in ("cua-vllm-holo", "cua-vllm-uimate")]
    print(f"EC2 instances: {ids or 'none'}\nModal apps: {apps}" + ("\nModal volumes: cua-hf-cache, cua-vllm-cache" if args.volumes else ""))
    if not args.yes:
        print("dry run; add --yes")
        return
    if ids:
        ec2.terminate_instances(InstanceIds=ids)
        print(f"terminated {len(ids)} instances")
    for app in apps:
        r = subprocess.run([MODAL, "app", "stop", app], capture_output=True, text=True)
        print(f"modal app stop {app}: {'ok' if r.returncode == 0 else r.stderr.strip()[-200:]}")
    if args.volumes:
        for vol in ("cua-hf-cache", "cua-vllm-cache"):
            r = subprocess.run([MODAL, "volume", "delete", vol, "--yes"], capture_output=True, text=True)
            print(f"modal volume delete {vol}: {'ok' if r.returncode == 0 else r.stderr.strip()[-200:]}")
    (ROOT / "aws" / "controller.json").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
