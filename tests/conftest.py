import pytest
from cryptography.fernet import Fernet

from app import create_app


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "none")
    return create_app({
        "TESTING": True,
        "INSTANCE_PATH": tmp_path,
        "DATABASE": str(tmp_path / "tests.sqlite3"),
        "SECRET_KEY": "test-only-session-secret",
        "TAXWISE_FERNET_KEY": Fernet.generate_key(),
        "SESSION_COOKIE_SECURE": False,
    })
