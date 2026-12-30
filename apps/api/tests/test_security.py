
import uuid
from types import SimpleNamespace

import pytest

import app.core.security as security
from app.core.exceptions import ValidationError


@pytest.fixture
def mock_settings(monkeypatch):
    settings = SimpleNamespace(
        JWT_SECRET_KEY="test-secret-key-for-testing-only",
        JWT_ALGORITHM="HS256",
        ACCESS_TOKEN_EXPIRE_MINUTES=15,
    )

    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: settings,
    )


def test_create_and_decode_access_token(mock_settings):
    user_id = uuid.uuid4()

    token = security.create_access_token(user_id)
    payload = security.decode_access_token(token)

    assert payload["sub"] == str(user_id)
    assert payload["type"] == "access"
    assert "exp" in payload
    assert "jti" in payload


def test_invalid_token_is_rejected(mock_settings):
    with pytest.raises(ValidationError):
        security.decode_access_token("invalid.token.value")


def test_tampered_token_is_rejected(mock_settings):
    user_id = uuid.uuid4()
    token = security.create_access_token(user_id)

    tampered_token = token[:-5] + "xxxxx"

    with pytest.raises(ValidationError):
        security.decode_access_token(tampered_token)
