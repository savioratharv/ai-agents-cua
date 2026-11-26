from dataclasses import asdict
import pytest
from harness.vote_policy import same_call, select, needs_more_samples


def call(name, **args):
    return {'name': name, 'args': args}


def click(x, label='OK button in Append Sheet dialog', y=500):
    return [call('click', x=x, y=y, element=label)]


def test_adjacent_different_controls_do_not_merge():
    assert not same_call(click(500, 'Save button')[0], click(510, 'Cancel button')[0])
    assert not same_call(click(500)[0], click(505, 'OK button in Pivot Layout dialog')[0])
    assert same_call(click(500)[0], click(505, 'Append Sheet dialog OK button')[0])


def test_case_and_whitespace_in_typed_content_matter():
    a=call('type',text='report.CSV',press_enter=True)
    assert not same_call(a,call('type',text='report.csv',press_enter=True))
    assert not same_call(a,call('type',text='report.CSV ',press_enter=True))
    assert not same_call(a,call('type',text='report.CSV',press_enter=False))
    assert same_call(a,a)


def test_hotkeys_normalize_aliases_and_modifier_order():
    assert same_call(call('hotkey',keys=['shift','control','s']),call('hotkey',keys='ctrl+shift+s'))
    assert not same_call(call('hotkey',keys=['ctrl','s']),call('hotkey',keys=['ctrl','shift','s']))


def test_nontransitive_coordinate_chain_never_counts_as_three_agreements():
    decision=select([click(100),click(125),click(150)])
    assert decision.group==2 and decision.members==(0,1)
    assert decision.runner_up==1 and decision.disagreement
    assert decision.margin==pytest.approx(1/3)


def test_completion_requires_matching_observed_evidence_and_actual_answer():
    def answer(content='Saved file', evidence='File reopened with requested content', status='MET'):
        return call('answer',content=content,progress=dict(status=status,evidence=evidence))
    assert same_call(answer(),answer())
    assert not same_call(answer(),answer(content='Something else'))
    assert not same_call(answer(),answer(evidence='I clicked Save'))
    assert not same_call(answer(),answer(status='ON_TRACK'))
    assert not same_call(call('answer',content='Done'),call('answer',content='Done'))


def test_unsupported_claims_do_not_outvote_supported_action():
    replies=[[call('answer',content='Done')],click(500),click(505)]
    decision=select(replies)
    assert decision.group==2 and decision.pick in (1,2)
    assert 'ordinary observation' in decision.inspection_note
    assert asdict(decision)['members']==(1,2)


def test_adaptive_uses_extra_samples_only_for_nonunanimous_three():
    assert not needs_more_samples([click(500),click(505),click(510)])
    assert needs_more_samples([click(500),click(505),click(900)])
    assert not needs_more_samples([click(500),click(505),click(900),click(100),click(200)])


def test_all_invalid_returns_fallback_metadata_without_synthesizing_action():
    decision=select([[],[],[]])
    assert decision.pick==0 and decision.group==0 and decision.disagreement
    assert needs_more_samples([[],[],[]])
    with pytest.raises(ValueError): select([])


def test_control_modifiers_scroll_amount_and_nonfinite_coordinates_matter():
    assert not same_call(call('click',x=500,y=500,element='row',hold=['ctrl']),
                         call('click',x=500,y=500,element='row'))
    assert not same_call(call('scroll',x=500,y=500,element='page',direction='down',amount=3),
                         call('scroll',x=500,y=500,element='page',direction='down',amount=10))
    assert select([click(float('nan')),click(500)]).pick==1
