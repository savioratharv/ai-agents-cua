"""Compact evidence audit; never treats unknown checks as passes."""
import argparse
import collections
import json
from pathlib import Path


def report(root):
    rows = [json.loads(line) for line in (root / 'summary.jsonl').read_text().splitlines()] if (root / 'summary.jsonl').exists() else []
    out = {'scored': len(rows), 'arms': {}, 'contracts': [], 'evidence_statuses': {}}
    for arm in ('contract_control', 'contract_evidence'):
        rs = [r for r in rows if r['arm'] == arm]
        cost = sum(r.get('router', {}).get('opus_usd', 0) +
                   (r.get('router', {}).get('shared_plan_usd', 0) if r.get('router', {}).get('shared_plan_reused') else 0)
                   for r in rs)
        passed = sum(isinstance(r.get('score'), (int, float)) and r['score'] >= 1 for r in rs)
        out['arms'][arm] = {'attempts': len(rs), 'passes': passed, 'standalone_api_usd': round(cost, 5),
                            'api_per_success': round(cost / passed, 5) if passed else None,
                            'statuses': dict(collections.Counter(r['status'] for r in rs))}
    for p in sorted((root / 'shared_plans' / 'contract-v1').glob('*.json')):
        saved = json.loads(p.read_text())
        from harness.document_contract import validate_contract
        try:
            obj = validate_contract(saved['plan'], saved['instruction'])
            out['contracts'].append({'cache': p.name, 'instruction': saved['instruction'], 'checks': obj['checks'], 'api_usd': saved['usd']})
        except (ValueError, TypeError, AttributeError) as e:
            out['contracts'].append({'cache': p.name, 'error': str(e)})
    counts = collections.Counter()
    for p in root.glob('*/*/traj.jsonl'):
        for line in p.read_text().splitlines():
            try:
                row = json.loads(line)
                if row.get('i', 0) != 0:
                    continue
                response = json.loads(row.get('response') or '{}')
                for event in response.get('router', []):
                    for ev in event.get('document_evidence', []):
                        counts[ev['status']] += 1
            except (ValueError, TypeError):
                continue
    out['evidence_statuses'] = dict(counts)
    return out


if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    print(json.dumps(report(parser.parse_args().root), indent=2))
