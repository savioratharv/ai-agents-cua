"""Run watcher on the controller; independent of laptop connectivity."""
import os
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
if os.geteuid() == 0:
    sys.exit('Run this watcher as the runner user (ubuntu), not root: tmux sockets and Modal credentials are user-scoped.')
ROOT=Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('run')
parser.add_argument('--shutdown-delay', type=int, default=None,
                    help='After cleanup, allow this many seconds for fetching before powering off')
parser.add_argument('--keep-controller-on-incomplete', action='store_true',
                    help='Keep SSH available for recovery unless every attempt is recorded; independent budget deadline still applies')
args = parser.parse_args()
if args.shutdown_delay is not None and not 0 <= args.shutdown_delay <= 600:
    parser.error('--shutdown-delay must be between 0 and 600 seconds')
run=args.run
log=ROOT/'logs'/f'{run}.log'
while True:
    alive=subprocess.run(['tmux','has-session','-t',run],capture_output=True).returncode==0
    finished=log.exists() and 'runner INFO finished:' in log.read_text(errors='replace')
    failures = 0
    invalid_repairs = 0
    results = ROOT / 'results' / run
    for path in results.glob('*/*/result.json'):
        try:
            row = json.loads(path.read_text())
            failures += row.get('status') in ('agent_error', 'eval_error')
        except (ValueError, OSError):
            pass
    for path in results.glob('*/*/traj.jsonl'):
        for line in path.read_text(errors='replace').splitlines():
            try:
                response = json.loads(json.loads(line).get('response') or '{}')
                invalid_repairs += sum(bool(e.get('repair_invalid')) for e in response.get('router', []))
            except (ValueError, TypeError):
                pass  # an in-progress line will be read on the next check
    if failures >= 2 or invalid_repairs >= 2:
        print(f'EARLY_STOP agent/eval failures={failures}, invalid repairs={invalid_repairs}', flush=True)
        break
    if finished or not alive:
        break
    time.sleep(10)
subprocess.run([sys.executable,str(ROOT/'scripts/stop_pilot.py'),run],check=True)
print('WATCHER_FINISHED',flush=True)

from run_completion import all_attempts_recorded
may_shutdown = not args.keep_controller_on_incomplete or all_attempts_recorded(results)
if not may_shutdown:
    print('INCOMPLETE_CONTROLLER_RETAINED_FOR_RECOVERY', flush=True)
if args.shutdown_delay is not None and may_shutdown:
    # shutdown -h +N creates pam_nologin immediately when N <= 5, blocking
    # the very SSH retrieval window we are trying to provide. Delay invocation.
    # The independent deadline/controller backstop must remain armed separately.
    print(f'FETCH_WINDOW_SECONDS={args.shutdown_delay}', flush=True)
    time.sleep(args.shutdown_delay)
    subprocess.run(['sudo', 'shutdown', '-h', 'now'], check=True)
