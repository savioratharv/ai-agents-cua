"""Bounded Holo-only report probe. Does not deploy GPU, call Opus, or execute actions.

Caller must independently provision a GPU deadline and completion cleanup.
Manifest cases: id, instruction, plan (scoped Opus-plan object), screenshot path.
Optional expected_context is scored after prediction and never enters prompts.
"""
import argparse
from functools import partial
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image
from harness import holo_agent
from harness.gate_contract import decide, normalized
from harness.llm import CallLog, make_client, chat
from harness.scoped_guard import parse_scoped_plan, REPORT_PROMPT, SCOPED_TOOLS


def load_cases(path, max_calls):
    cases = json.loads(path.read_text())['cases']
    if not isinstance(cases, list) or not 1 <= len(cases) <= max_calls:
        raise ValueError('Case count exceeds the explicit call limit or is empty')
    prepared, ids = [], set()
    for case in cases:
        if not isinstance(case.get('id'), str) or not case['id'] or case['id'] in ids:
            raise ValueError('Case IDs must be nonempty and unique')
        ids.add(case['id'])
        if not isinstance(case.get('instruction'), str) or not case['instruction'].strip():
            raise ValueError('Missing instruction')
        plan = parse_scoped_plan(json.dumps(case['plan']))
        screenshot = (path.parent / case['screenshot']).resolve()
        image = screenshot.read_bytes()
        with Image.open(screenshot) as im:
            im.verify()
        prepared.append((case, plan, image))
    return prepared


def run(cases, client, output):
    # Disable retry multiplication for this bounded diagnostic only.
    original_chat = holo_agent.chat
    holo_agent.chat = partial(chat, retries=0)
    try:
        with output.open('x') as stream:
            for case, plan, image in cases:
                log = CallLog()
                agent = holo_agent.HoloAgent(client, log)
                agent.check_progress = True
                agent.precondition_tools = SCOPED_TOOLS
                agent.precondition_prompt = REPORT_PROMPT
                agent.task_suffix = '\nExisting scoped plan:\n' + json.dumps(plan)
                row = dict(id=case['id'], screenshot_sha256=hashlib.sha256(image).hexdigest(),
                           actions_executed=False, opus_calls=0)
                try:
                    response, actions = agent.predict(case['instruction'], {'screenshot': image})
                    decision = decide(plan['gates'], agent.last_parsed, agent.last_preconditions)
                    row.update(response=json.loads(response), proposed_actions=actions,
                               decision=decision.action, reason=decision.reason,
                               report_present=isinstance(agent.last_preconditions, dict))
                    if 'expected_context' in case:
                        row['context_matches_review'] = (isinstance(agent.last_preconditions, dict) and
                            normalized(agent.last_preconditions.get('context')) == normalized(case['expected_context']))
                except Exception as error:
                    # Avoid recording exception text that may contain request credentials.
                    row['error_type'] = type(error).__name__
                row['calls'] = log.take()
                stream.write(json.dumps(row) + '\n')
                stream.flush()
                if 'error_type' in row:
                    break  # no automatic retries or continuation through broken infrastructure
    finally:
        holo_agent.chat = original_chat


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--max-calls', type=int, default=4)
    args = parser.parse_args()
    if not 1 <= args.max_calls <= 12:
        parser.error('max-calls must be 1..12')
    if args.out.exists():
        parser.error('Output exists; refusing to repeat a possibly paid probe')
    cases = load_cases(args.manifest, args.max_calls)
    run(cases, make_client(timeout=45), args.out)


if __name__ == '__main__':
    main()
