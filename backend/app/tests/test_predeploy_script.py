import os
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize('exit_code', [0, 37])
def test_predeploy_sets_bounds_directory_and_propagates_exit(tmp_path, exit_code):
    backend = Path(__file__).resolve().parents[2]
    flask = tmp_path / 'flask'
    flask.write_text(
        '#!/bin/sh\n'
        'printf "%s\\n" "$PWD" "$PGOPTIONS" "$@"\n'
        f'exit {exit_code}\n'
    )
    flask.chmod(0o700)
    result = subprocess.run(
        ['/bin/sh', str(backend / 'predeploy.sh')],
        cwd=tmp_path,
        env={'PATH': f'{tmp_path}:/usr/bin:/bin', 'PGOPTIONS': 'incorrect'},
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == exit_code
    assert result.stdout.splitlines() == [
        os.fspath(backend),
        '-c lock_timeout=5000 -c statement_timeout=60000',
        '--app', 'run.py', 'db', 'upgrade',
    ]
