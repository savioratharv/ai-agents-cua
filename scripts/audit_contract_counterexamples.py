"""Synthetic semantic audit of the pilot's generated checks; no VMs or API calls.

A deliberately wrong target/range should matter to the task, but these predicates
only inspect counts. Outputs are detector limitations, not benchmark outcomes.
"""
import io
import json
from pathlib import Path
import sys
import zipfile
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from harness.document_contract import validate_contract, evaluate_document


def zipped(parts):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for name, text in parts.items():
            z.writestr(name, text)
    return b.getvalue()


def verdicts(data, checks):
    return {c['id']: evaluate_document(data, c)['status'] for c in checks if c['op'] != 'unobservable'}


def audit(root):
    findings = []
    for p in sorted(root.glob('shared_plans/contract-v2/*.json')):
        saved = json.loads(p.read_text())
        obj = validate_contract(saved['plan'], saved['instruction'])
        if 'two column bar charts' in saved['instruction']:
            def charts(series):
                return zipped({f'xl/charts/chart{i}.xml':
                    '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart">'
                    '<c:chart><c:plotArea><c:barChart><c:barDir val="col"/><c:ser><c:val><c:numRef>'
                    f'<c:f>{series[i-1]}</c:f></c:numRef></c:val></c:ser></c:barChart></c:plotArea>'
                    '</c:chart></c:chartSpace>' for i in (1, 2)})
            good = verdicts(charts(['Sheet1!$I$3:$I$14', 'Sheet1!$I$20:$I$31']), obj['checks'])
            bad = verdicts(charts(['Sheet1!$Z$99:$Z$100'] * 2), obj['checks'])
            findings.append({'case': 'same chart counts/type, incorrect series ranges',
                             'expected_structure': good, 'wrong_series': bad,
                             'distinguished': good != bad})
        if 'Steinberg' in saved['instruction']:
            texts = [c['expected'] for c in obj['checks'] if c['op'] == 'text_contains']
            def doc(target):
                return zipped({'word/document.xml':
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    '<w:body><w:p><w:r><w:t>' + escape(' '.join(texts)) + '</w:t></w:r>'
                    '<w:bookmarkStart w:name="CitationTarget" w:id="1"/>'
                    f'<w:r><w:instrText> REF {target} </w:instrText></w:r>'
                    '</w:p></w:body></w:document>'})
            good = verdicts(doc('CitationTarget'), obj['checks'])
            bad = verdicts(doc('MissingTarget'), obj['checks'])
            findings.append({'case': 'citation and field present, REF target missing',
                             'matching_target': good, 'missing_target': bad,
                             'distinguished': good != bad})
    return findings


if __name__ == '__main__':
    print(json.dumps(audit(Path(sys.argv[1])), indent=2))
