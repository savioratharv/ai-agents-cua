"""Can a Sailbox host OSWorld's Docker VMs? A cents-level test.

  check     create one Sailbox, report KVM / CPU / Docker facts, keep it only if /dev/kvm exists
  osworld   on that box: download OSWorld's desktop image, boot one VM, time it, grab a screenshot,
            measure what the VM uses
  stop      terminate the box (also run automatically on failure; max lifetime is a backstop)

Reads SAIL_KEY from ../.env. The box id is kept in the scratchpad file given by --state.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QCOW_URL = "https://huggingface.co/datasets/xlangai/ubuntu_osworld/resolve/main/Ubuntu.qcow2.zip"
IMAGE = "happysixd/osworld-docker"


def load_key() -> None:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("SAIL_KEY="):
            os.environ["SAIL_API_KEY"] = line.split("=", 1)[1].strip().strip("'\"")
            return
    sys.exit("SAIL_KEY missing from .env")


def sh(sb, cmd: str, timeout: int = 600, check: bool = False):
    r = sb.run(cmd, timeout=timeout, user="0:0")
    out = (r.stdout or "") + (("\n[stderr] " + r.stderr) if r.stderr and r.stderr.strip() else "")
    print(f"$ {cmd}\n{out.rstrip()}\n[exit {r.exit_code}{' TIMEOUT' if r.timed_out else ''}]\n", flush=True)
    if check and r.exit_code != 0:
        raise RuntimeError(f"failed: {cmd}")
    return r


def cmd_check(args, sail) -> None:
    app = sail.App.find(name="osworld-test", mint_if_missing=True)
    t0 = time.time()
    sb = sail.Sailbox.create(
        app=app, name="kvm-check", image=sail.Image.devbox("amd64"),
        vcpu_count=8, memory_limit_gib=32, disk_limit_gib=128,
        max_lifetime_seconds=args.lifetime, auto_sleep=sail.AutoSleep.never(),
    )
    print(f"box {sb.sailbox_id} created in {time.time() - t0:.1f}s\n", flush=True)
    args.state.write_text(json.dumps({"id": sb.sailbox_id}))
    try:
        sh(sb, "id; uname -a; nproc; free -g; df -h / | tail -1")
        sh(sb, "grep -m1 'model name' /proc/cpuinfo; grep -cE 'vmx|svm' /proc/cpuinfo; "
               "systemd-detect-virt 2>/dev/null; cat /sys/devices/virtual/dmi/id/sys_vendor 2>/dev/null")
        kvm = sh(sb, "ls -l /dev/kvm && (lsmod | grep -i kvm || true)").exit_code == 0
        sh(sb, "docker version --format '{{.Server.Version}}'; docker info --format '{{.SecurityOptions}}'")
        if kvm:
            sh(sb, "docker run --rm --device /dev/kvm alpine sh -c 'ls -l /dev/kvm'", timeout=300)
        print("RESULT: /dev/kvm", "PRESENT, box kept for the osworld step" if kvm else "ABSENT")
        if not kvm:
            cmd_stop(args, sail)
    except BaseException:
        cmd_stop(args, sail)
        raise


def cmd_osworld(args, sail) -> None:
    sb = sail.Sailbox.get(json.loads(args.state.read_text())["id"])
    try:
        t0 = time.time()
        sh(sb, "mkdir -p /vm && cd /vm && "
               f"curl -sS -L --retry 5 -o Ubuntu.qcow2.zip {QCOW_URL} && ls -l Ubuntu.qcow2.zip",
           timeout=3600, check=True)
        print(f"download {time.time() - t0:.0f}s", flush=True)
        t1 = time.time()
        sh(sb, "cd /vm && (command -v unzip >/dev/null || (apt-get update -qq && apt-get install -y -qq unzip)) "
               "&& unzip -o -q Ubuntu.qcow2.zip && rm Ubuntu.qcow2.zip && ls -l /vm && df -h / | tail -1",
           timeout=3600, check=True)
        print(f"unzip {time.time() - t1:.0f}s", flush=True)
        sh(sb, f"docker pull -q {IMAGE}", timeout=1200, check=True)
        t2 = time.time()
        sh(sb, "docker run -d --name osw1 -e DISK_SIZE=32G -e RAM_SIZE=4G -e CPU_CORES=4 "
               "--cap-add NET_ADMIN --device /dev/kvm -v /vm/Ubuntu.qcow2:/System.qcow2:ro "
               f"-p 5000:5000 -p 8006:8006 -p 9222:9222 -p 8080:8080 {IMAGE}", check=True)
        ready = False
        while time.time() - t2 < 900:
            r = sb.run("curl -s -m 10 -o /tmp/shot.png -w '%{http_code}' localhost:5000/screenshot", timeout=30, user="0:0")
            if (r.stdout or "").strip() == "200":
                ready = True
                break
            time.sleep(10)
        print(f"VM {'READY' if ready else 'NOT READY'} after {time.time() - t2:.0f}s", flush=True)
        if ready:
            args.shot.write_bytes(sb.fs.read("/tmp/shot.png"))
            print(f"screenshot saved to {args.shot}")
            sh(sb, "curl -s -m 20 -X POST -H 'Content-Type: application/json' "
                   "-d '{\"command\": [\"uname\", \"-a\"], \"shell\": false}' localhost:5000/execute")
        sh(sb, "docker logs --tail 15 osw1 2>&1")
        print("idle usage, 3 samples 20 s apart:")
        for _ in range(3):
            sh(sb, "docker stats --no-stream --format '{{.Name}} cpu={{.CPUPerc}} mem={{.MemUsage}}'; "
                   "cat /proc/loadavg; free -m | sed -n 2p; df -h / | tail -1")
            time.sleep(20)
    except BaseException:
        cmd_stop(args, sail)
        raise


def cmd_stop(args, sail) -> None:
    if not args.state.exists():
        return
    box_id = json.loads(args.state.read_text())["id"]
    sail.Sailbox.get(box_id).terminate()
    print(f"terminated {box_id}")
    args.state.unlink()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["check", "osworld", "stop"])
    ap.add_argument("--state", type=Path, required=True, help="file holding the box id")
    ap.add_argument("--shot", type=Path, help="where to save the VM screenshot (osworld step)")
    ap.add_argument("--lifetime", type=int, default=7200, help="box max lifetime in seconds (backstop)")
    args = ap.parse_args()
    load_key()
    import sail
    {"check": cmd_check, "osworld": cmd_osworld, "stop": cmd_stop}[args.step](args, sail)


if __name__ == "__main__":
    main()
