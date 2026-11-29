"""Archive interrupted evidence and stale finish markers before an offline resume.

Run only while the experiment and its watchers are stopped. Completed results
and saved plan caches are never moved or rewritten. No evaluator is inspected.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.runner import load_attempts


def prepare(root, run, session, tasks, arms):
    results = root / 'results' / run
    attempts = load_attempts(tasks, 1, None, None, arms)
    completed = [a for a in attempts if (results/a.task/a.tag/'result.json').exists()]
    pending = [a for a in attempts if not (results/a.task/a.tag/'result.json').exists()]
    archive = results / 'resume_archive' / session
    archive.mkdir(parents=True, exist_ok=False)  # fail closed on duplicate preparation
    for a in pending:
        path = results/a.task/a.tag
        if path.exists():
            target = archive/'interrupted'/a.task/a.tag
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(target))
    for name in ('run.json', 'summary.jsonl', 'voids.jsonl'):
        path = results/name
        if path.exists():
            shutil.copy2(path, archive/name)
    # The unchanged watchdog must not see the previous session's finished line.
    for name in (run+'.log', run+'-watch.log'):
        path = root/'logs'/name
        if path.exists():
            shutil.move(str(path), str(archive/name))
    report = {'completed_preserved':len(completed), 'remaining':len(pending),
              'total':len(attempts), 'session':session}
    (archive/'resume.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('run'); ap.add_argument('session')
    ap.add_argument('--tasks', type=Path, required=True)
    ap.add_argument('--arms', nargs='+', required=True)
    args = ap.parse_args()
    for name in (args.run, args.session):
        if not name or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in name):
            ap.error('Use alphanumeric, hyphen or underscore names')
    if subprocess.run(['tmux','has-session','-t',args.run],capture_output=True).returncode == 0:
        ap.error('Run is active; refusing to change its evidence')
    print(json.dumps(prepare(ROOT,args.run,args.session,args.tasks,args.arms)))
