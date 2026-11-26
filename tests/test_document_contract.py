import io
import json
import zipfile
import pytest
from harness.document_contract import evaluate_document, validate_contract


def archive(xml):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr('content.xml', xml)
    return b.getvalue()


def check(**kw):
    return dict(id='C1', requirement_quote='two references', path='/home/user/a.odt',
                part='content.xml', xpath='.//text:reference-ref', op='count_eq', expected=2, **kw)


def test_real_nodes_not_visible_text():
    c = check()
    xml = '<root xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">{}</root>'
    assert evaluate_document(archive(xml.format('<p>two references</p>')), c)['status'] == 'NOT_MET'
    assert evaluate_document(archive(xml.format('<text:reference-ref/><text:reference-ref/>')), c)['status'] == 'MET'


def test_broken_or_unsupported_data_is_unknown():
    assert evaluate_document(b'broken', check())['status'] == 'UNKNOWN'
    c = check(); c.update(op='attribute_equals', attribute='style:color', expected='red')
    assert evaluate_document(archive('<root/>'), c)['status'] == 'UNKNOWN'


@pytest.mark.parametrize('path', ['/etc/secret.odt', '/home/user/../secret.odt', '/home/user/key.env'])
def test_reject_outside_document_paths(path):
    c = check(); c['path'] = path
    with pytest.raises(ValueError):
        validate_contract(json.dumps(dict(plan='Do it', checks=[c])), 'Add two references')


def test_requires_literal_task_grounding():
    with pytest.raises(ValueError):
        validate_contract(json.dumps(dict(plan='Do it', checks=[check()])), 'Something unrelated')


def test_treatment_blocks_then_repairs_persistent_failure(monkeypatch):
    from types import SimpleNamespace
    from harness.contract_router import ContractRouter
    from harness.router import Router
    holo = SimpleNamespace(reset=lambda *a, **k: None, task_suffix='', last_parsed=[],
                           discard_last_actions=lambda reason: None)
    r = ContractRouter(holo, None, evidence=True, max_steps=60)
    r.plan = json.dumps(dict(plan='Add two references', checks=[check()]))
    r.probe = SimpleNamespace(check=lambda _: [{'id':'C1','status':'NOT_MET'}])
    def finish(self, *args):
        self.events = []
        self.step += 1
        return 'done', ['DONE']
    monkeypatch.setattr(Router, 'predict', finish)
    assert r.predict('Add two references', {})[1] == ['WAIT']
    assert r.stats['takeovers'] == 0
    assert r.predict('Add two references', {})[1] == ['WAIT']
    assert r.stats['takeovers'] == 1
    assert r.predict('Add two references', {})[1] == ['DONE']
    assert r.check_rounds == 3


def test_unknown_never_buys_repair_and_control_never_probes(monkeypatch):
    from types import SimpleNamespace
    from harness.contract_router import ContractRouter
    from harness.router import Router
    for enabled in (False, True):
        holo = SimpleNamespace(reset=lambda *a, **k: None, task_suffix='')
        r = ContractRouter(holo, None, evidence=enabled)
        r.plan = json.dumps(dict(plan='Add two references', checks=[check()]))
        calls = []
        r.probe = SimpleNamespace(check=lambda _: calls.append(1) or [{'id':'C1','status':'UNKNOWN'}])
        def finish(self, *args):
            self.events = []
            return 'done', ['DONE']
        monkeypatch.setattr(Router, 'predict', finish)
        assert r.predict('Add two references', {})[1] == ['DONE']
        assert len(calls) == int(enabled)
        assert r.stats['takeovers'] == 0


def test_ooxml_chart_structure_across_parts_and_missing_charts():
    c = check(); c.update(part='xl/charts/chart*.xml', xpath='.//c:barChart')
    assert evaluate_document(archive('<root/>'), c)['status'] == 'NOT_MET'
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for i in (1,2):
            z.writestr(f'xl/charts/chart{i}.xml', '<root xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:barChart/></root>')
    assert evaluate_document(b.getvalue(), c)['status'] == 'MET'
