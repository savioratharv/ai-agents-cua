import io
from PIL import Image,ImageDraw
from harness.stall_evidence import StallEvidence
from harness.voting_reference.router import Router
from harness.demand_recovery import RecoveryRouter
from test_contingency_plan import build
from harness.offline import png


def screen(n=0):
    image=Image.new('RGB',(480,270),'white')
    ImageDraw.Draw(image).rectangle((200,100,200+10*n,108),fill='black')
    buf=io.BytesIO();image.save(buf,'PNG');return buf.getvalue()


def test_small_field_edits_are_progress_even_with_same_action():
    d=StallEvidence()
    for i in range(7):
        assert d.observe(screen(i),['step 1: type(2)']*3) is None
    assert d.quiet==0


def test_focus_select_type_commit_does_not_escalate_without_repetition():
    d=StallEvidence()
    for i,act in enumerate(['click(field)','hotkey(ctrl+a)','type(200)','click(label)','click(save)']):
        assert d.observe(screen(),[f'step {j}: {a}' for j,a in enumerate(['start',act])]) is None


def test_repeated_failed_action_and_cycle_are_detected():
    for acts in [['click(A)']*3,['click(A)','click(B)']*3]:
        d=StallEvidence();signals=[]
        for i in range(4):signals.append(d.observe(screen(),acts))
        assert signals[-1] and 'repeated' in signals[-1]


def test_progress_resets_stall_and_long_quiet_has_escape_hatch():
    d=StallEvidence()
    for i in range(8):assert d.observe(screen(),[f'click({i})']) is None
    assert '8 observations' in d.observe(screen(),['click(new)'])
    assert d.observe(screen(5),['click(new)']) is None and d.quiet==0


def test_shared_plan_baseline_preserves_original_advice_and_actions():
    a,c,adv=build(RecoveryRouter);a.stall_mode='baseline'
    b,bc,badv=build(Router)
    for i in range(5):
        assert a.predict('Task',{'screenshot':png('same')})==b.predict('Task',{'screenshot':png('same')})
    assert c.requests==bc.requests and adv.asked==badv.asked
