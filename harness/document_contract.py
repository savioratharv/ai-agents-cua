"""Bounded, read-only saved-document predicates. Never reads benchmark configs.

Predicates are planner hypotheses, not ground truth or a replacement for scoring.
Only explicit /home/user office-document paths are fetched; no model code runs.
"""
import io
import fnmatch
import collections
import json
from pathlib import PurePosixPath
import xml.etree.ElementTree as ET
import zipfile

import requests

NS = {k: f'urn:oasis:names:tc:opendocument:xmlns:{v}:1.0' for k, v in
      [('office', 'office'), ('text', 'text'), ('table', 'table'), ('draw', 'drawing'),
       ('chart', 'chart'), ('style', 'style')]}
NS.update(w='http://schemas.openxmlformats.org/wordprocessingml/2006/main',
          p='http://schemas.openxmlformats.org/presentationml/2006/main',
          a='http://schemas.openxmlformats.org/drawingml/2006/main',
          c='http://schemas.openxmlformats.org/drawingml/2006/chart',
          fo='urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0',
          xlink='http://www.w3.org/1999/xlink')
MAX_BYTES = 5_000_000
EXTENSIONS = {'.odt', '.ods', '.odp', '.docx', '.xlsx', '.pptx'}


def validate_contract(text, instruction):
    from harness.router import parse_json_decision
    obj = parse_json_decision(text, ('plan', 'checks'))
    if not isinstance(obj.get('plan'), str) or not obj['plan'].strip():
        raise ValueError('Missing execution plan')
    checks = obj.get('checks')
    if not isinstance(checks, list) or not 1 <= len(checks) <= 6:
        raise ValueError('Expected 1-6 checks')
    for i, c in enumerate(checks, 1):
        if c.get('id') != f'C{i}' or not c.get('requirement_quote') or c['requirement_quote'] not in instruction:
            raise ValueError('Check must quote the task and have a stable ID')
        if c.get('op') == 'unobservable':
            continue
        p = PurePosixPath(c.get('path', ''))
        if not str(p).startswith('/home/user/') or '..' in p.parts or p.suffix.lower() not in EXTENSIONS:
            raise ValueError('Unsupported document path')
        if c.get('op') not in ('count_eq', 'count_ge', 'text_contains', 'attribute_equals'):
            raise ValueError('Unsupported operation')
        if not isinstance(c.get('xpath'), str) or len(c['xpath']) > 500:
            raise ValueError('Invalid selector')
        if not isinstance(c.get('part'), str) or not c['part'].endswith('.xml'):
            raise ValueError('XML part required')
        if c['op'].startswith('count') and (type(c.get('expected')) is not int or not 0 <= c['expected'] <= 1000):
            raise ValueError('Invalid count')
        if c['op'] in ('text_contains', 'attribute_equals') and not isinstance(c.get('expected'), str):
            raise ValueError('Expected string')
        if c['op'] == 'attribute_equals' and not isinstance(c.get('attribute'), str):
            raise ValueError('Attribute required')
    return obj


def evaluate_document(data, check):
    """Unknown for unsupported/malformed/oversized data, never an implicit pass."""
    result = {'id': check['id'], 'requirement': check['requirement_quote'], 'status': 'UNKNOWN'}
    try:
        if len(data) > MAX_BYTES:
            raise ValueError('Document size limit')
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            parts = [p for p in z.infolist() if fnmatch.fnmatchcase(p.filename, check['part'])]
            if sum(p.file_size for p in parts) > MAX_BYTES:
                raise ValueError('XML size limit')
            nodes = []
            # Missing literal parts may be a bad schema. Missing wildcard parts
            # are a measurable zero (e.g. no charts created in an XLSX yet).
            if not parts and not any(x in check['part'] for x in '*?'):
                raise ValueError('Literal XML part absent')
            for part in parts:
                raw = z.read(part)
                if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
                    raise ValueError('DTD/entity unsupported')
                nodes.extend(ET.fromstring(raw).findall(check['xpath'], NS))
        op, expected = check['op'], check['expected']
        if op.startswith('count'):
            observed = len(nodes)
            passed = observed == expected if op == 'count_eq' else observed >= expected
        else:
            if not nodes:
                raise ValueError('Selector matched nothing; selector may be wrong')
            if op == 'text_contains':
                observed = [''.join(n.itertext()) for n in nodes]
                passed = any(expected in x for x in observed)
            else:
                attr = check['attribute']
                if ':' in attr and not attr.startswith('{'):
                    prefix, local = attr.split(':', 1)
                    attr = '{' + NS[prefix] + '}' + local
                observed = [n.get(attr) for n in nodes]
                if any(x is None for x in observed):
                    raise ValueError('Missing attribute; inherited styles are unsupported')
                passed = all(x == expected for x in observed)
        result.update(status='MET' if passed else 'NOT_MET', observed=str(observed)[:600], expected=expected)
    except (ValueError, KeyError, TypeError, SyntaxError, ET.ParseError, zipfile.BadZipFile) as e:
        result['reason'] = str(e)[:200]
    return result


class DocumentProbe:
    def __init__(self, base):
        self.base = base.rstrip('/')

    def inventory(self):
        # Fixed read-only command, never composed from model output.
        script = r"find /home/user -maxdepth 4 -type f \( -name '*.odt' -o -name '*.ods' -o -name '*.odp' -o -name '*.docx' -o -name '*.xlsx' -o -name '*.pptx' \) -not -path '*/.*' -size -5000k -print 2>/dev/null | head -n 12"
        try:
            r = requests.post(self.base + '/execute', json={'command': script, 'shell': True}, timeout=8)
            r.raise_for_status()
            paths = r.json().get('output', '').splitlines()[:6]
            inventory = []
            for path in paths:
                item = {'path': path}
                try:
                    data = self.read_document(path)
                    with zipfile.ZipFile(io.BytesIO(data)) as z:
                        parts = [p for p in z.infolist() if p.filename.endswith('.xml')]
                        item['xml_parts'] = [p.filename for p in parts][:60]
                        counts = collections.Counter()
                        remaining = MAX_BYTES
                        for part in parts[:60]:
                            if part.file_size > remaining:
                                break
                            remaining -= part.file_size
                            raw = z.read(part)
                            if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
                                continue
                            for node in ET.fromstring(raw).iter():
                                if node.tag.rsplit('}', 1)[-1] in ('sldId', 'reference-ref', 'reference-mark-start',
                                        'barChart', 'chart', 'page', 'instrText', 'fldSimple', 'table'):
                                    counts[part.filename + ' :: ' + node.tag] += 1
                        item['structural_counts'] = dict(counts)
                except (requests.RequestException, ValueError, zipfile.BadZipFile, ET.ParseError):
                    item['structure'] = 'unavailable'
                inventory.append(item)
            return json.dumps(inventory)[:7000]
        except (requests.RequestException, ValueError):
            return '(inventory unavailable; use unobservable rather than guessing paths)'

    def read_document(self, path):
        with requests.post(self.base + '/file', data={'file_path': path}, timeout=8, stream=True) as r:
            r.raise_for_status()
            chunks, size = [], 0
            for chunk in r.iter_content(65536):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError('Document size limit')
                chunks.append(chunk)
            return b''.join(chunks)

    def check(self, checks):
        documents, results = {}, []
        for c in checks:
            if c['op'] == 'unobservable':
                results.append({'id': c['id'], 'status': 'UNKNOWN', 'reason': 'No supported predicate'})
                continue
            try:
                path = c['path']
                if path not in documents:
                    documents[path] = self.read_document(path)
                results.append(evaluate_document(documents[path], c))
            except (requests.RequestException, ValueError) as e:
                results.append({'id': c['id'], 'status': 'UNKNOWN', 'reason': type(e).__name__})
        return results
