
from app.services.refresh_token_service import (
    generate_refresh_token,
    hash_refresh_token,
)


def test_refresh_tokens_are_unique():
    token_one = generate_refresh_token()
    token_two = generate_refresh_token()

    assert token_one != token_two


def test_refresh_token_is_not_stored_as_plain_text():
    raw_token = generate_refresh_token()
    hashed_token = hash_refresh_token(raw_token)

    assert hashed_token != raw_token
    assert len(hashed_token) == 64


def test_same_token_produces_same_hash():
    raw_token = generate_refresh_token()

    first_hash = hash_refresh_token(raw_token)
    second_hash = hash_refresh_token(raw_token)

    assert first_hash == second_hash


def test_different_tokens_produce_different_hashes():
    token_one = generate_refresh_token()
    token_two = generate_refresh_token()

    assert hash_refresh_token(token_one) != hash_refresh_token(token_two)
