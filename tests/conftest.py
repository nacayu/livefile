"""Shared test setup.

Tests run with a throwaway security file whose trusted networks include
loopback, so the Flask test client behaves like the pre-auth suite. Individual
tests can point SECURITY_FILE somewhere else to exercise the gate.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def _test_security(tmp_path, monkeypatch):
    import server

    monkeypatch.setattr(server, 'SECURITY_FILE', tmp_path / 'security.json')
    # A CLI/server subprocess imports server afresh and must use the same
    # throwaway login configuration.
    monkeypatch.setenv('LIVEFILE_SECURITY_FILE', str(server.SECURITY_FILE))
    data = server.load_security()
    server.set_admin_password(data, 'admin', 'secret')
    data['trusted_networks'] = ['127.0.0.1', '::1']
    data['session_secret'] = 'test-secret'
    data['public_aliases'] = []
    server.save_security(data)
    server._WRITE_BUCKETS.clear()
    yield
