"""Stop the named pilot deployment and verify state, including racing stops."""
import json
import subprocess


def stop_app(modal, app):
    def inventory():
        result = subprocess.run([str(modal), 'app', 'list', '--json'],
                                capture_output=True, text=True, check=True, timeout=30)
        rows = json.loads(result.stdout)
        if not isinstance(rows, list):
            raise ValueError('Unexpected Modal inventory')
        return [row for row in rows if row.get('description') == app or row.get('app_id') == app]

    def stopped(row):
        return row.get('state') == 'stopped' and str(row.get('tasks')) == '0'

    try:
        rows = inventory()
        for row in rows:
            if not stopped(row):
                try:
                    subprocess.run([str(modal), 'app', 'stop', '-y', row['app_id']],
                                   capture_output=True, check=False, timeout=30)
                except subprocess.TimeoutExpired:
                    pass  # A timeout may still have stopped the app; verify below.
        final = inventory()
        # Absence alone is not proof that an app was stopped in this workspace.
        return bool(final) and all(stopped(row) for row in final)
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError):
        return False
