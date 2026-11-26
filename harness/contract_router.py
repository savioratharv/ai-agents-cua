"""Shared-contract Probe control vs bounded saved-document feedback treatment."""
import json
from pathlib import Path

from harness.router import Router, CONTEXT
from harness.document_contract import validate_contract

CONTRACT_PROMPT = CONTEXT + '''
Write a short execution plan and 1-6 read-only saved-document checks in ONE JSON object.
Use only the task and screenshot. Never invent filenames, expected content or derived numbers.
Each check must quote a literal substring of the task in requirement_quote, have a stable
ID C1, C2, etc, and explain a necessary condition for that requirement. These predicates
are partial evidence, never proof that the whole task is complete. For unknown paths,
inherited styles, live application state or unsupported formats use op=unobservable.
Schema: {{"plan":"numbered execution plan including saving and UI inspection",
"checks":[{{"id":"C1","requirement_quote":"literal task substring",
"op":"count_eq|count_ge|text_contains|attribute_equals|unobservable",
"path":"/home/user/exact/output.odt","part":"content.xml",
"xpath":".//text:reference-ref","expected":1,"attribute":"text:ref-name"}}]}}
count operations count matched XML nodes; text_contains checks one matched node contains
expected text; attribute_equals requires every matched node's DIRECT attribute equal
expected. It does not resolve style inheritance. XPath is Python ElementTree subset,
with ODF prefixes office,text,table,draw,chart,style,fo,xlink; OOXML prefixes
w (Word), p (Presentation), a (Drawing), c (Chart); or Clark names.
ZIP part accepts glob patterns. For XLSX charts use xl/charts/chart*.xml, XPath
.//c:barChart with count_eq for chart count. Missing wildcard parts count as zero.
Use word/document.xml for DOCX; ppt/presentation.xml with .//p:sldId for slide count.
ODF embedded chart parts can use Object */content.xml. Prefer the actual initial
XML inventory and structural counts supplied below. A count check proves only that
necessary structure exists; it does NOT prove correct data, slide order or formatting.
Do not infer a full result from a passing necessary-condition check.
For unsupported requirements use unobservable and put a concrete UI inspection in plan.
Include exact IDs in the plan. Keep the response under 700 words.
'''


class ContractRouter(Router):
    def __init__(self, *args, evidence=False, **kwargs):
        self.use_evidence = evidence
        self.probe = None
        self.contract = None
        self.pending_ids = set()
        self.check_rounds = 0
        self.last_evidence = []
        # Separate cache from old plaintext checkpoint plans. Both new arms share it.
        if kwargs.get('shared_plan_dir'):
            kwargs['shared_plan_dir'] = str(Path(kwargs['shared_plan_dir']) / 'contract-v2')
        super().__init__(*args, arm='holo_probe', **kwargs)

    def _opus(self, kind, system, text, png):
        if kind == 'plan':
            system = CONTRACT_PROMPT.format(max_steps=self.max_steps)
            text += '\nInitial office-document paths (read-only inventory; both arms see this):\n' + (self.probe.inventory() if self.probe else '(unavailable)')
        if kind == 'repair' and self.last_evidence:
            text += '\nRead-only saved-file observations (partial, may be stale until saved):\n' + json.dumps(self.last_evidence)
        return super()._opus(kind, system, text, png)

    def predict(self, instruction, obs):
        response, actions = super().predict(instruction, obs)
        if self.contract is None:
            self.contract = validate_contract(self.plan, instruction)
            self.holo.task_suffix += ('\nUse stable C1/C2 IDs in progress.checkpoint. '
                'An intended action is not evidence. Inspect the whole task before DONE.')
        # No extra calls for control. Trigger treatment only on completion; at most
        # two blocked claims, with ordinary local correction before paid repair.
        if not self.use_evidence or 'DONE' not in actions or self.probe is None:
            return response, actions
        if self.check_rounds >= 3:
            self.stats['contract_limit_reached'] = 1
            return response, actions
        self.check_rounds += 1
        self.last_evidence = self.probe.check(self.contract['checks'])
        self.stats['contract_checks'] = self.check_rounds
        self.events.append({'document_evidence': self.last_evidence, 'step': self.step})
        failed = {r['id'] for r in self.last_evidence if r['status'] == 'NOT_MET'}
        # UNKNOWN never buys repair or becomes MET; checks cannot certify completion.
        if failed and self.check_rounds < 3:
            persistent = failed & self.pending_ids
            self.pending_ids = failed
            self.holo.discard_last_actions('Saved-file checks contradict completion. Save and inspect/correct: ' + json.dumps(self.last_evidence))
            self.holo.last_parsed = []
            # Remove the unexecuted finish from the router's short action history.
            self.history = [h for h in self.history if not h.startswith(f'step {self.step}: answer(')]
            actions = ['WAIT']
            self.stats['contract_blocked'] = self.stats.get('contract_blocked', 0) + 1
            if persistent and self.stats['takeovers'] < 2 and self.max_steps - self.step >= 3:
                self._start_local_repair('Persistent saved-file contradiction: ' + json.dumps(self.last_evidence))
        else:
            self.pending_ids = failed
        return json.dumps({'inner': response, 'router': self.events}), actions
