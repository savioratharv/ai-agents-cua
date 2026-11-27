"""Controller-side read-only GPU samples while the named experiment is alive."""
import datetime
import json
from pathlib import Path
import subprocess
import sys
import time
run=sys.argv[1]
root=Path(__file__).resolve().parents[1]
modal=str(root/'.venv/bin/modal')
out=root/'results'/run/'gpu_utilization.jsonl'
out.parent.mkdir(parents=True,exist_ok=True)
while subprocess.run(['tmux','has-session','-t',run],capture_output=True).returncode==0:
    row={'time':datetime.datetime.now(datetime.timezone.utc).isoformat()}
    try:
        r=subprocess.run([modal,'container','list','--json'],capture_output=True,text=True,timeout=20,check=True)
        candidates=[x for x in json.loads(r.stdout) if x.get('app_name')=='cua-vllm-holo']
        row['containers']=len(candidates)
        if len(candidates)==1 and candidates[0].get('start_time')!='Pending':
            r=subprocess.run([modal,'container','exec','--no-pty',candidates[0]['container_id'],'--',
                'nvidia-smi','--query-gpu=utilization.gpu,memory.used,memory.total,power.draw',
                '--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=25)
            row.update(returncode=r.returncode,sample=r.stdout.strip()[:500])
    except (subprocess.SubprocessError,ValueError,OSError) as e:
        row['error']=type(e).__name__
    with out.open('a') as f: f.write(json.dumps(row)+'\n')
    time.sleep(60)
