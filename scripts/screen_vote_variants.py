"""Bounded Holo-only frozen-screen screening; no actions or Opus calls.

Manifest: {"cases":[{"id":"...","instruction":"...","plan":"...",
"screenshot":"relative.png","subgoal":"visible current stage",
"history_text":"optional observed history","review":{...}}]}.
Only instruction, plan, history_text and screenshot enter requests. The subgoal
variant receives a reasoning instruction, not a manually supplied stage label.
Manifest subgoal and review fields are never sent.

Caller must warm the endpoint and arm independent deadline/completion cleanup.
Default worst case per case: 9 requests,20 candidates. Optional inspection adds
one request/candidate on baseline disagreement; its action is proposed only.
"""
from __future__ import annotations
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import copy
import hashlib
import json
from pathlib import Path
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from PIL import Image
from harness.holo_agent import SYSTEM_PROMPT, PROGRESS_PROMPT, PROGRESS_TOOLS
from harness.llm import CallLog, chat, make_client, reasoning_of, MAX_NEW_TOKENS
from harness.vote import parse_message, vote

VARIANTS=('baseline5','subgoal5','diverse5','adaptive3_5')
STRATEGIES=(
    'Consider the most direct visible UI action for the current step.',
    'Consider a supported keyboard shortcut or focused text entry, if appropriate.',
    'Check the current selection/focus before choosing the next action.',
    'Look for an unmet prerequisite or unexpected dialog before proceeding.',
    'Consider a cheap inspection action if needed evidence is not visible; otherwise proceed.'
)


def load_cases(path):
    cases=json.loads(path.read_text())['cases']
    if not isinstance(cases,list) or not 1<=len(cases)<=6:
        raise ValueError('Expected one to six frozen cases')
    seen=set(); prepared=[]
    for case in cases:
        for key in ('id','instruction','plan'):
            if not isinstance(case.get(key),str) or not case[key].strip():
                raise ValueError('Missing case field: '+key)
        if case['id'] in seen: raise ValueError('Duplicate case ID')
        seen.add(case['id'])
        image_path=(path.parent/case['screenshot']).resolve()
        with Image.open(image_path) as im: im.verify()
        data=image_path.read_bytes()
        prepared.append((case,data))
    return prepared


def messages_for(case,image,variant,extra=''):
    # Explicit allowlist: no evaluator, score, expected action or review fields.
    text=case['instruction']+'\n\nExisting plan:\n'+case['plan']
    if case.get('history_text'):
        text+='\n\nPreviously observed history (not a new action):\n'+case['history_text']
    if variant=='subgoal5':
        text+=('\n\nBefore selecting an action, identify the current plan stage from this screenshot and '
               'observed history, distinguish observed facts from intended actions, and identify the '
               'visible change expected from your next action. Do this in your ordinary reasoning; '
               'do not invent a stage or add new tool fields.')
    if extra: text+='\n\n'+extra
    return [{'role':'system','content':SYSTEM_PROMPT+PROGRESS_PROMPT},
            {'role':'user','content':text},
            {'role':'user','content':[{'type':'text','text':'Current screenshot; propose one action, do not execute it.'},
                {'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(image).decode()}}]}]


class Limits:
    def __init__(self,max_requests,max_candidates):
        self.max_requests=max_requests;self.max_candidates=max_candidates
        self.requests=0;self.candidates=0;self.lock=threading.Lock();self.stop=threading.Event()
    def reserve(self,n):
        with self.lock:
            if self.stop.is_set(): raise RuntimeError('Screening stopped after earlier error')
            if self.requests+1>self.max_requests or self.candidates+n>self.max_candidates:
                raise RuntimeError('Screening call/sample limit reached')
            self.requests+=1;self.candidates+=n


def sample(client,limits,case,image,variant,n,seed,extra=''):
    limits.reserve(n);log=CallLog()
    response=chat(client,log,retries=0,model='holo',messages=messages_for(case,image,variant,extra),
                  tools=copy.deepcopy(PROGRESS_TOOLS),tool_choice='required',temperature=0.8,
                  seed=seed,n=n)
    candidates=[]
    for choice in response.choices:
        msg=choice.message
        candidates.append({'calls':parse_message(msg),'reasoning':reasoning_of(msg),'content':msg.content,
            'raw_tool_calls':[{'id':c.id,'name':c.function.name,'arguments':c.function.arguments}
                              for c in getattr(msg,'tool_calls',None) or []]})
    if len(candidates)!=n: raise ValueError('Endpoint returned unexpected candidate count')
    return candidates,log.take()


def annotate(candidates):
    replies=[c['calls'] for c in candidates]
    pick,group=vote(replies)
    result={'pick':pick,'group':group,'selected':candidates[pick]}
    # Optional second voter only replays existing samples, never invokes a model.
    try:
        from harness.vote_policy import select
    except ImportError:
        return result
    strict=select(replies)
    result['strict']={k:getattr(strict,k) for k in ('pick','group','members','runner_up','margin','disagreement','inspection_note')}
    return result


def run_variant(client,limits,case,image,variant,seed,baseline=None):
    row={'id':case['id'],'variant':variant,'seed':seed,'screenshot_sha256':hashlib.sha256(image).hexdigest(),
         'actions_executed':False,'opus_calls':0,'calls':[],'candidates':[]}
    start=time.monotonic()
    try:
        if variant=='inspect_disagreement':
            if baseline is None or 'error_type' in baseline:
                row['skipped']='baseline unavailable';return row
            if baseline['vote']['group']>=3:
                row['skipped']='baseline has a majority';return row
            row['baseline_candidate_source']={'id':baseline['id'],'variant':baseline['variant']}
            alternatives=[c['calls'] for c in baseline['candidates']]
            extra=('Independent candidates disagreed about the next action. These are UNEXECUTED proposals, '
                   'not observed history: '+json.dumps(alternatives)+
                   '\nPropose one low-risk observation or reversible inspection that would distinguish them. '
                   'Do not declare completion merely because candidates agree; no paid advisor is available.')
            cs,logs=sample(client,limits,case,image,'baseline5',1,seed+100,extra)
            row['candidates']+=cs;row['calls']+=logs
        elif variant=='diverse5':
            for i,strategy in enumerate(STRATEGIES):
                cs,logs=sample(client,limits,case,image,variant,1,seed+i,
                    strategy+' Do not force a different action if it is inappropriate; follow the same task and plan.')
                row['candidates']+=cs;row['calls']+=logs
        else:
            n=3 if variant=='adaptive3_5' else 5
            cs,logs=sample(client,limits,case,image,variant,n,seed)
            row['candidates']+=cs;row['calls']+=logs
            if variant=='adaptive3_5' and vote([c['calls'] for c in cs])[1]<3:
                cs,logs=sample(client,limits,case,image,variant,2,seed+3)
                row['candidates']+=cs;row['calls']+=logs
        row['vote']=annotate(row['candidates'])
    except Exception as error:
        row['error_type']=type(error).__name__
        limits.stop.set()  # queued jobs skip network; already in-flight requests may finish
    finally:
        row['wall_seconds']=round(time.monotonic()-start,3)
    row['usage']={key:sum(c.get(key) or 0 for c in row['calls'])
                  for key in ('prompt_tokens','completion_tokens')}
    return row


def run(cases,client,out,workers=2,seed=41,inspection=False,max_requests=54,max_candidates=120,variants=VARIANTS):
    if out.exists():raise ValueError('Output exists; refusing repeat')
    if not variants or len(set(variants))!=len(variants) or any(v not in VARIANTS for v in variants):
        raise ValueError('Choose unique known variants')
    if inspection and 'baseline5' not in variants:
        raise ValueError('Inspection requires baseline5 samples')
    needed_requests=len(cases)*(sum({'baseline5':1,'subgoal5':1,'diverse5':5,'adaptive3_5':2}[v] for v in variants)+int(inspection))
    needed_candidates=len(cases)*(5*len(variants)+int(inspection))
    if needed_requests>max_requests or needed_candidates>max_candidates:
        raise ValueError('Worst-case manifest exceeds request/candidate limits')
    if not 1<=workers<=4:raise ValueError('workers must be 1..4')
    limits=Limits(max_requests,max_candidates)
    with out.open('x') as stream,ThreadPoolExecutor(max_workers=workers) as pool:
        futures={}
        for case,image in cases:
            case_seed=seed+int(hashlib.sha256(case['id'].encode()).hexdigest()[:6],16)
            for variant in variants:
                f=pool.submit(run_variant,client,limits,case,image,variant,case_seed)
                futures[f]=(case,image,variant,case_seed)
        baseline_rows=[]
        for f in as_completed(futures):
            row=f.result();stream.write(json.dumps(row)+'\n');stream.flush()
            case,image,variant,case_seed=futures[f]
            if variant=='baseline5':baseline_rows.append((case,image,case_seed,row))
        if inspection and not limits.stop.is_set():
            inspect_futures=[pool.submit(run_variant,client,limits,c,im,'inspect_disagreement',s,r)
                             for c,im,s,r in baseline_rows]
            for f in as_completed(inspect_futures):
                stream.write(json.dumps(f.result())+'\n');stream.flush()
        summary={'kind':'accounting','reserved_requests':limits.requests,'reserved_candidates':limits.candidates,
                 'maximum_completion_tokens_reserved':limits.candidates*MAX_NEW_TOKENS,
                 'aborted':limits.stop.is_set(),'opus_calls':0,'actions_executed':False}
        stream.write(json.dumps(summary)+'\n')
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--workers',type=int,default=2);parser.add_argument('--seed',type=int,default=41)
    parser.add_argument('--inspection',action='store_true')
    parser.add_argument('--timeout',type=float,default=90,help='Per request timeout; allow shared-GPU queueing')
    parser.add_argument('--variants',nargs='+',choices=VARIANTS,default=list(VARIANTS))
    parser.add_argument('--max-requests',type=int,default=54);parser.add_argument('--max-candidates',type=int,default=120)
    args=parser.parse_args()
    if args.out.exists():parser.error('Output exists; refusing repeat')
    cases=load_cases(args.manifest)
    if not 1<=args.timeout<=180:parser.error('timeout must be 1..180 seconds')
    requests=len(cases)*(sum({'baseline5':1,'subgoal5':1,'diverse5':5,'adaptive3_5':2}[v] for v in args.variants)+int(args.inspection))
    candidates=len(cases)*(5*len(args.variants)+int(args.inspection))
    if requests>args.max_requests or candidates>args.max_candidates:
        parser.error('Worst-case manifest exceeds explicit limits')
    if args.inspection and 'baseline5' not in args.variants:parser.error('Inspection requires baseline5')
    print(json.dumps(run(cases,make_client(timeout=args.timeout),args.out,args.workers,args.seed,args.inspection,
                         args.max_requests,args.max_candidates,args.variants)))

if __name__=='__main__':main()
