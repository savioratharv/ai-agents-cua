#!/usr/bin/env bash
# Watch a controller run; the moment it finishes, crashes or its tmux session disappears, stop the GPU and fetch.
#   scripts/watch_run.sh <run-name> [modal-app]
set -u
RUN=$1; APP=${2:-cua-vllm-holo}
cd "$(dirname "$0")/.."
PY=.venv/bin/python
remote() { $PY - "$1" <<'PYEOF'
import subprocess, sys
sys.path.insert(0, "scripts")
import controller as c
r = subprocess.run(c.ssh_cmd(c.state()["ip"], sys.argv[1]), capture_output=True, text=True, timeout=60)
print(r.stdout, end="")
PYEOF
}
while true; do
  # A resumed run appends to the same log, so read only from the latest launch's "N attempts (M to do)" line on;
  # otherwise the previous launch's "finished:" line ends the watch at once (it did, once, on a resume).
  out=$(remote "cd ~/cua; start=\$(grep -n 'runner INFO [0-9]* attempts (' logs/$RUN.log | tail -1 | cut -d: -f1); seg() { tail -n +\${start:-1} logs/$RUN.log; }; seg | grep -cE 'runner INFO slot .* score='; seg | grep -m1 -E 'runner INFO finished:'; tmux has-session -t $RUN 2>/dev/null && echo ALIVE" 2>/dev/null)
  if ! echo "$out" | head -1 | grep -qE '^[0-9]+$'; then  # the check itself failed (ssh hiccup): don't act on it
    echo "$(date -u +%H:%M) check failed, retrying"; sleep 60; continue
  fi
  echo "$(date -u +%H:%M) $(echo "$out" | head -1) attempts scored"
  # End only on the runner's own "finished:" line or its tmux session exiting. Tracebacks in the log are
  # usually logged-and-handled errors (e.g. a spot request refused), not the end of the run.
  if echo "$out" | grep -q "finished:" || ! echo "$out" | grep -q ALIVE; then
    echo "run ended: $(echo "$out" | sed -n 2p)"; break
  fi
  sleep 60
done
.venv/bin/modal app stop -y "$APP" 2>&1 | tail -1; echo "GPU stopped $(date -u +%H:%M)"
$PY scripts/controller.py fetch 2>&1 | tail -1
