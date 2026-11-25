"""Run watcher on the controller; independent of laptop connectivity."""
import os
from pathlib import Path
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
run=sys.argv[1]
log=ROOT/'logs'/f'{run}.log'
while True:
    alive=subprocess.run(['tmux','has-session','-t',run],capture_output=True).returncode==0
    finished=log.exists() and 'runner INFO finished:' in log.read_text(errors='replace')
    if finished or not alive:
        break
    time.sleep(10)
subprocess.run([sys.executable,str(ROOT/'scripts/stop_pilot.py'),run],check=True)
print('WATCHER_FINISHED',flush=True)
