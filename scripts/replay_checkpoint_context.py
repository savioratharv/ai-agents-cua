"""Offline plumbing check on saved observations; no model calls or evaluator data."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from harness.anirudh_additive import AdditiveRouter

class Recorder:
    def __init__(self): self.text = ''
    def ask(self, system, text, png):
        self.text = text
        return 'offline replay', 0

root=Path(sys.argv[1])
counts={'advice_events':0,'enriched':0,'missing_latest_report':0}
for path in sorted(root.glob('*/*/traj.jsonl')):
    previous=None
    seen=set()
    for line in path.read_text().splitlines():
        row=json.loads(line)
        if row['step'] in seen: continue  # several executed actions can share one model turn
        seen.add(row['step'])
        response=json.loads(row['response'])
        for event in response.get('router',[]):
            if event.get('opus')!='advice': continue
            counts['advice_events']+=1
            router=object.__new__(AdditiveRouter)
            router.checkpoint_advice=True;router.checkpoint_reports=[previous]
            router.plan_dir=None;router.events=[];router.advisor=Recorder()
            router.stats={'checkpoint_advice':0,'opus_calls':0,'opus_usd':0,'screens_sent':0}
            router._opus('advice','unchanged upstream prompt','unchanged context',b'')
            assert router.stats['opus_calls']==1
            if previous:
                assert 'unverified model reports' in router.advisor.text
                assert previous['status'] in router.advisor.text
                assert router.stats['checkpoint_advice']==1
                counts['enriched']+=1
            else:
                assert router.advisor.text=='unchanged context'
                counts['missing_latest_report']+=1
        previous=None
        for call in response.get('calls',[]):
            report=call.get('args',{}).get('progress')
            if (isinstance(report,dict) and report.get('status') in ('ON_TRACK','MET','NOT_MET','UNCERTAIN')
                and all(isinstance(report.get(k),str) and report[k].strip() for k in ('expected','evidence'))):
                previous=report
print(json.dumps(counts,indent=2))
assert counts['enriched']>0, 'No real advice event exercised the revised treatment'
