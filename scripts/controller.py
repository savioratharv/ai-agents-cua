"""The AWS controller machine that runs harness/runner.py next to the OSWorld VMs.

    python scripts/controller.py up        # start it (on-demand t3.xlarge, Ubuntu 24.04), or reuse a running one
                                           # it terminates itself after --hours (default 8); `up` again re-arms that
    python scripts/controller.py sync      # copy code, task lists and the VLLM_* / OPUS_* / CMU_API_KEY / OPEN_ROUTER_KEY settings
    python scripts/controller.py setup     # install OSWorld's requirements (CPU torch) into ~/cua/.venv
    python scripts/controller.py run -- --agent stub --run vmtest --only 2ad9387a   # runner args after --
    python scripts/controller.py status    # runner log tail + running OSWorld VMs
    python scripts/controller.py fetch     # copy results/ back here
    python scripts/controller.py stop RUN  # stop a run: Ctrl-C the runner, which terminates its VMs
    python scripts/controller.py down      # terminate the controller

Uses the restricted AWS profile `osworld` here; on the controller, boto3 uses its instance role.
"""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "aws" / "config.json").read_text())
STATE = ROOT / "aws" / "controller.json"
AZ = "us-east-1d"
SYNC = ["harness", "third_party", "tasks", "scripts", "modal_app", "tests", "aws/config.json", "OSWorld"]
USER_DATA = """#!/bin/bash
set -eux
apt-get update -y
apt-get install -y python3-venv python3-dev rsync tmux git build-essential
sudo -u ubuntu bash -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'
touch /var/lib/cloud/instance/cua-ready
"""


def ec2():
    return boto3.session.Session(profile_name=CFG["profile"], region_name=CFG["region"]).client("ec2")


def state() -> dict:
    if not STATE.exists():
        sys.exit("no controller; run `up` first")
    return json.loads(STATE.read_text())


def ssh_cmd(host: str, command: str | None = None, tty: bool = False) -> list[str]:
    base = ["ssh", "-i", CFG["key_path"], "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30",
            # quoted: ssh splits an unquoted value at spaces (a repo path like ".../AI Agents/...")
            "-o", f'UserKnownHostsFile="{(ROOT / "aws" / "known_hosts").as_posix()}"']
    if tty:
        base.append("-t")
    return base + [f"ubuntu@{host}"] + ([command] if command else [])


def ssh(command: str, check: bool = True) -> int:
    return subprocess.run(ssh_cmd(state()["ip"], command), check=check).returncode


def ensure_ssh_rule(client) -> None:
    ip = urllib.request.urlopen("https://checkip.amazonaws.com", timeout=10).read().decode().strip()
    sg = client.describe_security_groups(GroupIds=[CFG["controller_security_group"]])["SecurityGroups"][0]
    cidrs = {r["CidrIp"] for p in sg["IpPermissions"] if p.get("FromPort") == 22 for r in p.get("IpRanges", [])}
    if f"{ip}/32" not in cidrs:
        client.authorize_security_group_ingress(GroupId=sg["GroupId"], IpPermissions=[
            {"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22, "IpRanges": [{"CidrIp": f"{ip}/32"}]}])
        print(f"allowed SSH from your current IP")


def cmd_up(args) -> None:
    # Backstop against a forgotten controller: it shuts itself down after --hours, and a shutdown terminates it
    # (InstanceInitiatedShutdownBehavior). Calling `up` on a running controller re-arms the timer from now.
    minutes = int(args.hours * 60)
    client = ec2()
    ensure_ssh_rule(client)
    if STATE.exists():
        st = json.loads(STATE.read_text())
        res = client.describe_instances(InstanceIds=[st["id"]])["Reservations"]  # empty once a terminated one is purged
        if res and res[0]["Instances"][0]["State"]["Name"] in ("pending", "running"):
            ssh(f"sudo shutdown -h +{minutes}", check=False)
            print(f"controller already up: {st['id']}; it now terminates itself in {args.hours:g} h")
            return
    ssm = boto3.session.Session(profile_name=CFG["profile"], region_name=CFG["region"]).client("ssm")
    ami = ssm.get_parameter(Name="/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id")["Parameter"]["Value"]
    inst = client.run_instances(
        ImageId=ami, InstanceType="t3.xlarge", MinCount=1, MaxCount=1, KeyName=CFG["key_name"],
        IamInstanceProfile={"Name": CFG["controller_instance_profile"]},
        UserData=USER_DATA + f"shutdown -h +{minutes}\n", InstanceInitiatedShutdownBehavior="terminate",
        NetworkInterfaces=[{"DeviceIndex": 0, "SubnetId": CFG["subnets_by_az"][AZ], "AssociatePublicIpAddress": True,
                            "Groups": [CFG["controller_security_group"]]}],
        BlockDeviceMappings=[{"DeviceName": "/dev/sda1", "Ebs": {"VolumeSize": 60, "VolumeType": "gp3"}}],
        TagSpecifications=[{"ResourceType": "instance", "Tags": [{"Key": "project", "Value": "osworld"},
                                                                 {"Key": "role", "Value": "controller"},
                                                                 {"Key": "Name", "Value": "osworld-controller"}]}],
    )["Instances"][0]
    iid = inst["InstanceId"]
    print(f"launched {iid}; waiting for it to run")
    client.get_waiter("instance_running").wait(InstanceIds=[iid])
    ip = client.describe_instances(InstanceIds=[iid])["Reservations"][0]["Instances"][0]["PublicIpAddress"]
    STATE.write_text(json.dumps({"id": iid, "ip": ip, "started": time.time()}, indent=1))
    for _ in range(60):
        if subprocess.run(ssh_cmd(ip, "test -f /var/lib/cloud/instance/cua-ready"), capture_output=True).returncode == 0:
            print(f"controller ready at {ip}; it terminates itself in {args.hours:g} h (`up` again to re-arm)")
            return
        time.sleep(10)
    sys.exit("controller did not finish booting in 10 minutes; check `status`")


def cmd_sync(_args) -> None:
    ip = state()["ip"]
    env = dict(line.split("=", 1) for line in (ROOT / ".env").read_text().splitlines() if "=" in line)
    remote_env = "".join(f"export {k}={shlex.quote(v.strip())}\n" for k, v in env.items()
                         if k.startswith(("VLLM_", "OPUS_")) or k in ("CMU_API_KEY", "OPEN_ROUTER_KEY"))
    subprocess.run(ssh_cmd(ip, "mkdir -p ~/cua/aws && umask 077 && cat > ~/cua/.env.sh"), input=remote_env.encode(), check=True)
    if not shutil.which("rsync"):
        push_tar(ip)
        print("synced (tar over ssh: no local rsync, so files deleted here are not deleted there)")
        return
    rsh = " ".join(shlex.quote(c) for c in ssh_cmd(ip)[:-1])
    subprocess.run(["rsync", "-az", "--delete-after", "--relative", "-e", rsh,
                    "--exclude", "__pycache__", "--exclude", ".git", "--exclude", "OSWorld/cache",
                    "--exclude", "OSWorld/logs", *SYNC, f"ubuntu@{ip}:cua/"], cwd=ROOT, check=True)
    print("synced")


def sync_excluded(rel: str) -> bool:
    """The rsync excludes above, for the tar fallback (rel: a posix path relative to the repo)."""
    parts = rel.split("/")
    return "__pycache__" in parts or ".git" in parts or any(
        rel == p or rel.startswith(p + "/") for p in ("OSWorld/cache", "OSWorld/logs"))


def push_tar(ip: str) -> None:
    """Without rsync (e.g. Git Bash on Windows): stream SYNC as a tar over ssh and unpack it into ~/cua."""
    def keep(info: tarfile.TarInfo):
        if sync_excluded(info.name):
            return None
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        return info
    proc = subprocess.Popen(ssh_cmd(ip, "mkdir -p ~/cua && tar -xzf - -C ~/cua --no-same-owner"), stdin=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=proc.stdin, mode="w|gz") as tar:
            for path in SYNC:
                tar.add(ROOT / path, arcname=path, filter=keep)
    finally:
        proc.stdin.close()
    if proc.wait() != 0:
        sys.exit(f"sync failed: remote tar exited with {proc.returncode}")


def pull_tar(ip: str, remote_dir: str, required: bool = True) -> None:
    """Without rsync: stream ~/cua/<remote_dir> back as a tar and unpack it under the repo, merging like rsync."""
    cmd = f"cd ~/cua && if [ -d {remote_dir} ]; then tar -cf - {remote_dir}; fi"
    proc = subprocess.Popen(ssh_cmd(ip, cmd), stdout=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
            for member in tar:
                tar.extract(member, ROOT, filter="data")  # "data": no absolute paths, links out, or special files
    except tarfile.ReadError:  # empty stream: the directory doesn't exist there
        if required:
            sys.exit(f"fetch failed: nothing to read from ~/cua/{remote_dir}")
    finally:
        proc.stdout.close()
    if proc.wait() != 0 and required:
        sys.exit(f"fetch failed: remote tar exited with {proc.returncode}")


def cmd_setup(_args) -> None:
    ssh("cd ~/cua && export PATH=$HOME/.local/bin:$PATH && uv venv -q --python 3.12 .venv && "
        "uv pip install -q --python .venv/bin/python torch==2.5.1+cpu torchvision==0.20.1+cpu --index-url https://download.pytorch.org/whl/cpu && "
        "uv pip install -q --python .venv/bin/python -r OSWorld/requirements.txt openai anthropic boto3 pytest && "
        ".venv/bin/python -m pytest tests -q")


def cmd_run(args) -> None:
    runner_args = " ".join(shlex.quote(a) for a in args.rest)
    name = next((args.rest[i + 1] for i, a in enumerate(args.rest) if a == "--run"), "run")
    ssh(f"cd ~/cua && mkdir -p logs && tmux new-session -d -s {shlex.quote(name)} "
        f"'source .env.sh; .venv/bin/python -m harness.runner {runner_args} 2>&1 | tee -a logs/{name}.log'")
    print(f"started in tmux session {name}; `status` to follow")


def cmd_status(_args) -> None:
    ssh("cd ~/cua && tmux ls 2>/dev/null; for f in logs/*.log; do echo \"== $f\"; tail -n 15 \"$f\"; done", check=False)
    vms = ec2().describe_instances(Filters=[{"Name": "tag:project", "Values": ["osworld"]},
                                            {"Name": "instance-state-name", "Values": ["pending", "running"]}])
    rows = [(i["InstanceId"], next((t["Value"] for t in i.get("Tags", []) if t["Key"] in ("run", "role")), "?"),
             i.get("InstanceLifecycle", "on-demand")) for r in vms["Reservations"] for i in r["Instances"]]
    print(f"{len(rows)} OSWorld instances running:")
    for row in rows:
        print("  ", *row)


def cmd_fetch(_args) -> None:
    ip = state()["ip"]
    if not shutil.which("rsync"):  # tar re-copies everything each time (rsync copies only what changed)
        pull_tar(ip, "results")
        pull_tar(ip, "logs", required=False)
        print("fetched into results/ and logs/ (tar over ssh)")
        return
    rsh = " ".join(shlex.quote(c) for c in ssh_cmd(ip)[:-1])
    subprocess.run(["rsync", "-az", "-e", rsh, f"ubuntu@{ip}:cua/results/", str(ROOT / "results") + "/"], check=True)
    subprocess.run(["rsync", "-az", "-e", rsh, f"ubuntu@{ip}:cua/logs/", str(ROOT / "logs") + "/"], check=False)
    print("fetched into results/ and logs/")


def cmd_stop(args) -> None:
    ssh(f"tmux send-keys -t {shlex.quote(args.name)} C-c", check=False)
    print("sent Ctrl-C; the runner terminates its VMs on exit (check `status`)")


def cmd_down(_args) -> None:
    st = state()
    ec2().terminate_instances(InstanceIds=[st["id"]])
    STATE.unlink()
    print(f"terminated controller {st['id']}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("sync", "setup", "status", "fetch", "down"):
        sub.add_parser(name)
    p = sub.add_parser("up")
    p.add_argument("--hours", type=float, default=8.0, help="terminate the controller this long from now")
    p = sub.add_parser("run")
    p.add_argument("rest", nargs=argparse.REMAINDER)
    p = sub.add_parser("stop")
    p.add_argument("name")
    args = ap.parse_args()
    if args.cmd == "run" and args.rest[:1] == ["--"]:
        args.rest = args.rest[1:]
    globals()[f"cmd_{args.cmd}"](args)


if __name__ == "__main__":
    main()
