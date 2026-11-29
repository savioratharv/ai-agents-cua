"""Determine recorded coverage before powering off a resumable controller."""
import json


def all_attempts_recorded(results):
    try:
        expected = json.loads((results / 'run.json').read_text())['attempts']
        if type(expected) is not int or expected <= 0:
            return False
        records = list(results.glob('*/*/result.json'))
        if len(records) != expected:
            return False
        return all(isinstance(json.loads(path.read_text()), dict) for path in records)
    except (OSError, ValueError, KeyError, TypeError):
        return False
