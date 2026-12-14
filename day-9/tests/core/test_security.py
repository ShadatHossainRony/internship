"""Password hashing and JWTs: pure functions, no database."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import Settings
from app.core.exceptions import InvalidToken
from app.core.security import (
    create_access_token,
    hash_password,
    read_access_token,
    verify_password,
)
from tests.helpers import PASSWORD

KEY = "k" * 32
SETTINGS = Settings(_env_file=None, database_url="postgresql://unused", jwt_secret_key=KEY)


def test_hashes_are_salted_argon2id(password_hash):
    again = hash_password(PASSWORD)
    assert password_hash.startswith("$argon2id$") and again.startswith("$argon2id$")
    assert password_hash != again
    assert PASSWORD not in password_hash


def test_verify_password(password_hash):
    assert verify_password(PASSWORD, password_hash) == (True, None)
    assert verify_password("wrong password", password_hash) == (False, None)


def test_hash_made_with_weaker_settings_is_upgraded():
    old = PasswordHash((Argon2Hasher(time_cost=1, memory_cost=8192),)).hash(PASSWORD)
    valid, new_hash = verify_password(PASSWORD, old)
    assert valid
    assert new_hash.startswith("$argon2id$") and new_hash != old


def test_token_round_trip():
    user_id = uuid.uuid4()
    token = create_access_token(user_id, SETTINGS)
    claims = jwt.decode(token, KEY, algorithms=["HS256"])
    assert claims["sub"] == str(user_id)
    assert claims["exp"] - claims["iat"] == SETTINGS.access_token_expire_minutes * 60
    assert read_access_token(token, SETTINGS) == user_id


NOW = datetime.now(UTC)
VALID = {"sub": str(uuid.uuid4()), "iat": NOW, "exp": NOW + timedelta(minutes=5)}
EXPIRED = VALID | {"exp": NOW - timedelta(seconds=1)}


def without(claim: str) -> dict:
    return {name: value for name, value in VALID.items() if name != claim}


@pytest.mark.parametrize(
    "claims, key, algorithm, reason",
    [
        pytest.param(EXPIRED, KEY, "HS256", "ExpiredSignatureError", id="expired"),
        pytest.param(VALID, "x" * 32, "HS256", "InvalidSignatureError", id="other key"),
        pytest.param(VALID, KEY * 2, "HS512", "InvalidAlgorithmError", id="other algorithm"),
        pytest.param(VALID, None, "none", "InvalidAlgorithmError", id="unsigned"),
        pytest.param(without("exp"), KEY, "HS256", "MissingRequiredClaimError", id="no exp"),
        pytest.param(without("sub"), KEY, "HS256", "MissingRequiredClaimError", id="no sub"),
        pytest.param(VALID | {"sub": "admin"}, KEY, "HS256", "ValueError", id="sub not a uuid"),
    ],
)
def test_bad_tokens_are_refused_with_a_reason(claims, key, algorithm, reason):
    with pytest.raises(InvalidToken) as error:
        read_access_token(jwt.encode(claims, key, algorithm=algorithm), SETTINGS)
    assert error.value.reason == reason
    assert error.value.message == "Could not validate credentials"


@pytest.mark.parametrize("token", ["", "abc", "abc.def.ghi"])
def test_malformed_tokens_are_refused(token):
    with pytest.raises(InvalidToken) as error:
        read_access_token(token, SETTINGS)
    assert error.value.reason == "DecodeError"


def test_changed_payload_breaks_the_signature():
    header, _, signature = create_access_token(uuid.uuid4(), SETTINGS).split(".")
    payload = create_access_token(uuid.uuid4(), SETTINGS).split(".")[1]
    with pytest.raises(InvalidToken) as error:
        read_access_token(f"{header}.{payload}.{signature}", SETTINGS)
    assert error.value.reason == "InvalidSignatureError"
