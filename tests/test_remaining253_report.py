from scripts.remaining253_report import api_cost, summarize


def test_voting_plan_is_charged_once_and_takeover_not_doubled():
    row = dict(arm='dev_vote', router=dict(opus_usd=.03, takeover_usd=.01,
               attributed_plan_usd=.02, plan_preparation_usd=.02))
    assert abs(api_cost(row)-.05) < 1e-9


def test_shared_checkpoint_plan_attribution():
    row = dict(arm='anirudh_checkpoint', router=dict(opus_usd=.03, shared_plan_usd=.02))
    assert api_cost(row) == .03
    row['router']['shared_plan_reused'] = 1
    assert api_cost(row) == .05


def test_evaluation_errors_keep_cost_but_have_no_invented_score():
    rows = [dict(arm='dev_done', status='done', score=1., router={'opus_usd':.1}),
            dict(arm='dev_done', status='eval_error', router={'opus_usd':.2})]
    result = summarize(rows)
    assert result['attempts'] == 2 and result['scored'] == 1
    assert result['mean_score'] == 1 and result['full_passes'] == 1
    assert abs(result['api_per_attempt']-.15) < 1e-9
