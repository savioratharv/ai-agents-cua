import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from run_completion import all_attempts_recorded


def test_incomplete_or_corrupt_evidence_keeps_controller(tmp_path):
    assert not all_attempts_recorded(tmp_path)
    (tmp_path / 'run.json').write_text(json.dumps({'attempts': 2}))
    record = tmp_path / 'task' / 'arm' / 'result.json'
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({'status': 'done'}))
    assert not all_attempts_recorded(tmp_path)
    other = tmp_path / 'task' / 'arm2' / 'result.json'
    other.parent.mkdir(parents=True)
    other.write_text('{')
    assert not all_attempts_recorded(tmp_path)
    other.write_text(json.dumps({'status': 'eval_error'}))
    assert all_attempts_recorded(tmp_path)  # Recorded errors must not be rerun.


def test_archive_does_not_count_as_completed(tmp_path):
    (tmp_path / 'run.json').write_text(json.dumps({'attempts': 1}))
    record = tmp_path / 'resume_archive' / 'session' / 'task' / 'arm' / 'result.json'
    record.parent.mkdir(parents=True)
    record.write_text('{}')
    assert not all_attempts_recorded(tmp_path)
