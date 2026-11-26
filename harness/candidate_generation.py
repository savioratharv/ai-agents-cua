"""Bounded Holo candidate generation; caller executes only the selected message.

No Opus calls, tool execution, history mutation, forced WAIT, or iterative voting.
All successful request usage is appended to the supplied CallLog. Diversity uses
five different prompts; adaptive sampling uses the original voter's unanimity
criterion to isolate compute allocation from optional strict final selection.
"""
from __future__ import annotations
import copy
import json

from harness.llm import chat

SUBGOAL_INSTRUCTION=(
    'Before selecting an action, identify the current plan stage from this screenshot and '
    'observed history, distinguish observed facts from intended actions, and identify the '
    'visible change expected from your next action. Do this in your ordinary reasoning; '
    'do not invent a stage or add new tool fields.'
)
STRATEGIES=(
    'Consider the most direct visible UI action for the current step.',
    'Consider a supported keyboard shortcut or focused text entry, if appropriate.',
    'Check the current selection/focus before choosing the next action.',
    'Look for an unmet prerequisite or unexpected dialog before proceeding.',
    'Consider a cheap inspection action if needed evidence is not visible; otherwise proceed.'
)
STRATEGY_SUFFIX=' Do not force a different action if it is inappropriate; follow the same task and plan.'


def _with_instruction(request, instruction):
    """Put guidance beside the task, as in screening, without changing live history."""
    result=copy.deepcopy(request)
    if instruction:
        for message in result['messages']:
            if message.get('role')=='user' and isinstance(message.get('content'),str):
                message['content']+='\n\n'+instruction
                break
        else:
            result['messages'].append({'role':'user','content':instruction})
    return result


def sample_candidates(client,log,request:dict,*,subgoal=False,diverse=False,adaptive=False,strict=False,inspect=False):
    """Return (selected_message, metadata), with at most five samples + one inspection.

Only returned message should enter the executed agent history. candidate_calls
contains proposed, unexecuted actions for audit, including each candidate's own
progress report. An inspection is merely a proposed action; its safety/correctness
is not certified, and it does not automatically trigger Opus repair.
"""
    if diverse and adaptive:
        raise ValueError('Diverse and adaptive sampling cannot be combined')
    if not isinstance(request.get('messages'),list):
        raise ValueError('Request requires messages')
    from harness.vote import parse_message, vote
    base=_with_instruction(request,SUBGOAL_INSTRUCTION if subgoal else '')
    base.pop('n',None);base.pop('retries',None)
    seed=base.get('seed',0)
    if not isinstance(seed,int):raise ValueError('Seed must be an integer')
    candidates=[];requests=0;start=len(log.calls)

    def sample(n,offset=0,instruction=''):
        nonlocal requests
        req=_with_instruction(base,instruction)
        req.update(n=n,seed=seed+offset)
        requests+=1
        response=chat(client,log,retries=0,**req)
        if len(response.choices)!=n:
            raise ValueError('Endpoint returned unexpected candidate count')
        candidates.extend(choice.message for choice in response.choices)

    if diverse:
        for i,strategy in enumerate(STRATEGIES):sample(1,i,strategy+STRATEGY_SUFFIX)
    else:
        sample(3 if adaptive else 5)
        if adaptive and vote([parse_message(m) for m in candidates])[1]<3:
            sample(2,3)
    parsed=[parse_message(m) for m in candidates]
    original_pick,original_group=vote(parsed)
    pick,group=original_pick,original_group
    strict_metadata=None
    if strict:
        from harness.vote_policy import select
        decision=select(parsed)
        pick,group=decision.pick,decision.group
        strict_metadata={k:getattr(decision,k) for k in
                         ('pick','group','members','runner_up','margin','disagreement','inspection_note')}
    primary_n=len(candidates)
    inspection_proposed=False
    if inspect and group*2<=primary_n:
        instruction=('Independent candidates disagreed about the next action. These are UNEXECUTED proposals, '
                     'not observed history: '+json.dumps(parsed)+
                     '\nPropose one low-risk observation or reversible inspection that would distinguish them. '
                     'Do not declare completion merely because candidates agree; no paid advisor is available.')
        sample(1,100,instruction)
        pick=primary_n;inspection_proposed=True
        parsed.append(parse_message(candidates[-1]))
    usage={key:sum(c.get(key) or 0 for c in log.calls[start:])
           for key in ('prompt_tokens','completion_tokens','cached_tokens')}
    metadata={'pick':pick,'group':group,'n':len(candidates),'primary_n':primary_n,'requests':requests,
              'original_pick':original_pick,'original_group':original_group,'candidate_calls':parsed,
              'inspection_proposed':inspection_proposed,'usage':usage,
              'subgoal':subgoal,'diverse':diverse,'adaptive':adaptive,'strict':strict}
    if strict_metadata is not None:metadata['strict_decision']=strict_metadata
    return candidates[pick],metadata
