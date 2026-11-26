"""Two frozen-frame Holo probes; no Opus client or desktop action execution."""
import json
import sys
from pathlib import Path
from functools import partial
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from harness import holo_agent
from harness.holo_agent import HoloAgent
from harness.llm import CallLog, chat, make_client
from harness.simple_probe import SimpleProbe
from scripts.probe_scoped_reports import load_cases

class FrozenPlan(SimpleProbe):
    def _opus(self, kind, system, text, png):
        if kind != 'plan':
            raise RuntimeError('Paid calls forbidden in screenshot diagnostic')
        return self.frozen_plan


def main():
    source=ROOT/'results/scoped-report-probe-v1/manifest.json'
    out=ROOT/'results/simple-report-probe-v1/probe.jsonl'
    if out.exists():
        raise SystemExit('Output exists; refusing repeat')
    cases=load_cases(source,2)
    plans=[
        'Create Sheet2, then select Sheet1 source data. Create a Product/Revenue sum pivot on Sheet2 A1 and a Sales Channel/Revenue sum pivot on Sheet2 E1. WHEN Pivot Table Layout is open, EXPECT the correct row field, Sum of Revenue, and a non-overlapping destination; IF WRONG correct the fields before confirming. WHEN both tables exist, inspect totals and save. Creating Sheet2 is an earlier setup step, not a failed pivot checkpoint.',
        'Read the default terminal profile UUID, then read its default-size-columns to confirm the schema path. Set that profile to 132 columns and 43 rows. WHEN about to set a value, EXPECT the UUID and a successful settings read in the terminal; IF WRONG reread the profile/path. WHEN both settings are changed, read both back and expect 132 and 43 before finishing.'
    ]
    out.parent.mkdir(exist_ok=True)
    client=make_client(timeout=45)
    holo_agent.chat=partial(chat,retries=0)
    with out.open('x') as stream:
        for (case,_,image),plan in zip(cases,plans):
            log=CallLog(); h=HoloAgent(client,log); r=FrozenPlan(h,None,max_steps=60); r.frozen_plan=plan
            row={'id':case['id'],'plan':plan,'plan_source':'manual compression of prior Opus plan for interface diagnostic','actions_executed':False,'opus_calls':0}
            try:
                response,actions=r.predict(case['instruction'],{'screenshot':image})
                row.update(response=json.loads(response),proposed_actions=actions,held=actions==['WAIT'],takeovers=r.stats['takeovers'])
            except Exception as e:
                row['error_type']=type(e).__name__
            row['calls']=log.take(); stream.write(json.dumps(row)+'\n'); stream.flush()
            if 'error_type' in row: break

if __name__=='__main__': main()
