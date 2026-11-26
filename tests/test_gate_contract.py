"""Contract tests, not model-performance claims or counterfactual task scores."""
from harness.gate_contract import decide


PIVOT = dict(id='G2', tool='click', target_contains='OK', scope='Pivot Table Layout')
OK = dict(name='click', args={'element': 'OK button in Append Sheet dialog'})


def report(context, checks):
    return dict(context=context, context_evidence='Visible dialog title: ' + context, checks=checks)


def check(status='satisfied', gate='G2'):
    return dict(id=gate, status=status, evidence='Destination field shows Sheet2; source is Sheet1')


def test_append_sheet_ok_does_not_match_pivot_scope():
    assert decide([PIVOT], [OK], report('Append Sheet', [])).action == 'allow'


def test_pivot_ok_still_requires_current_evidence():
    assert decide([PIVOT], [OK], report('Pivot Table Layout', [])).action == 'inspect'
    assert decide([PIVOT], [OK], report('Pivot Table Layout', [check()])).action == 'allow'


def test_task_progress_is_not_a_precondition_verdict():
    r = report('Pivot Table Layout', [check()])
    r['progress'] = {'status': 'ON_TRACK'}
    assert decide([PIVOT], [OK], r).action == 'allow'
    r['checks'] = []
    r['progress']['status'] = 'MET'
    assert decide([PIVOT], [OK], r).action == 'inspect'


def test_unknown_scope_cannot_bypass_gate_or_request_paid_repair():
    for r in (None, {}, report('', []), dict(context='Append Sheet', checks=[])):
        assert decide([PIVOT], [OK], r).action == 'inspect'


def test_explicit_contradiction_is_required_for_repair_signal():
    assert decide([PIVOT], [OK], report('Pivot Table Layout', [check('violated')])).action == 'repair_candidate'
    for checks in ([check('unknown')], [check(gate='G1')], [check(), check()], []):
        assert decide([PIVOT], [OK], report('Pivot Table Layout', checks)).action == 'inspect'


def test_finish_is_universal_and_cannot_reuse_old_gate():
    finish = dict(id='FINISH', tool='answer', target_contains='', scope='*')
    call = dict(name='answer', args={'content': 'done'})
    assert decide([finish], [call], report('Any app', [check()])).action == 'inspect'
    assert decide([finish], [call], report('Any app', [check(gate='FINISH')])).action == 'allow'


def test_batched_actions_do_not_share_one_report():
    assert decide([PIVOT], [OK, OK], report('Append Sheet', [])).action == 'inspect'
