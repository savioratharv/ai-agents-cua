"""Controller-side deadline backstop: stop only this pilot's GPU and workers."""
import json
import os
from pathlib import Path
import subprocess
import sys
from modal_cleanup import stop_app
if os.geteuid() == 0:
    sys.exit('Run cleanup as the runner user (ubuntu), not root: tmux sockets and Modal credentials are user-scoped.')
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.chdir(ROOT)
os.environ['MODAL_CONFIG_PATH']=str(Path.home()/'.modal.toml')
run=sys.argv[1]
# Stop the run first so it cannot allocate another worker during cleanup.
subprocess.run(['tmux','kill-session','-t',run],check=False)
try:
    gpu_stopped = stop_app(ROOT/'.venv/bin/modal', 'cua-vllm-holo')
finally:
    from harness.aws_spot import terminate_run
    cfg=json.loads((ROOT/'aws/config.json').read_text())
    print('Stopped worker instances:',terminate_run(run,region=cfg['region']),flush=True)

if not gpu_stopped:
    sys.exit('Worker cleanup attempted, but GPU shutdown could not be verified.')
