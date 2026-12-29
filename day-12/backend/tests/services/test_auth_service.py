"""AuthService: registration, login and tokens, with a fake repository and a mock session."""

import uuid
from datetime import UTC, datetime

import pytest

from app.core.exceptions import EmailAlreadyRegistered, InvalidCredentials, InvalidToken
from app.core.security import DUMMY_HASH, create_access_token
from app.schemas.user import UserRegister
from tests.helpers import PASSWORD, register_payload


def test_register_stores_only_a_hash(auth_service, users, session, caplog):
    user = auth_service.register(UserRegister(**register_payload()))
    assert users.get(user.id) is user
    assert user.password_hash.startswith("$argon2id$") and PASSWORD not in user.password_hash
    session.commit.assert_called_once()
    assert f"user_registered user={user.id}" in caplog.text


def test_register_refuses_a_taken_email_in_any_case(auth_service, session, member):
    with pytest.raises(EmailAlreadyRegistered):
        auth_service.register(UserRegister(**register_payload(email=member.email.upper())))
    session.commit.assert_not_called()


def test_login_returns_a_token_for_the_user(auth_service, session, member):
    token = auth_service.login(f"  {member.email.upper()} ", PASSWORD, ip="10.0.0.1")
    assert token.expires_in == auth_service.settings.access_token_expire_minutes * 60
    assert auth_service.user_from_token(token.access_token, ip="10.0.0.1") is member
    session.commit.assert_not_called()


def test_wrong_password_and_unknown_email_fail_the_same_way(auth_service, member, caplog):
    for email, password in [(member.email, "wrong password"), ("nobody@example.com", PASSWORD)]:
        with pytest.raises(InvalidCredentials):
            auth_service.login(email, password, ip="10.0.0.1")
    assert caplog.text.count("login_failed ip=10.0.0.1") == 2
    assert member.email not in caplog.text


def test_unknown_email_still_checks_a_hash(auth_service, monkeypatch):
    """Skipping the check would answer faster for unknown emails and reveal which ones exist."""
    checked = []

    def verify_password(password, hashed):
        checked.append(hashed)
        return False, None

    monkeypatch.setattr("app.services.auth.verify_password", verify_password)
    with pytest.raises(InvalidCredentials):
        auth_service.login("nobody@example.com", PASSWORD, ip="-")
    assert checked == [DUMMY_HASH]


def test_outdated_hash_is_replaced_at_login(auth_service, session, member, monkeypatch):
    monkeypatch.setattr("app.services.auth.verify_password", lambda pw, hashed: (True, "$new"))
    auth_service.login(member.email, PASSWORD, ip="-")
    assert member.password_hash == "$new"
    session.commit.assert_called_once()


def test_soft_deleted_user_cant_log_in_or_use_an_old_token(auth_service, member):
    token = create_access_token(member.id, auth_service.settings)
    member.deleted_at = datetime.now(UTC)
    with pytest.raises(InvalidCredentials):
        auth_service.login(member.email, PASSWORD, ip="-")
    with pytest.raises(InvalidToken):
        auth_service.user_from_token(token, ip="-")


def test_bad_token_is_logged_with_its_reason(auth_service, caplog):
    with pytest.raises(InvalidToken):
        auth_service.user_from_token("not-a-token", ip="10.0.0.1")
    assert "invalid_token reason=DecodeError ip=10.0.0.1" in caplog.text


def test_token_of_a_missing_user_is_refused(auth_service):
    token = create_access_token(uuid.uuid4(), auth_service.settings)
    with pytest.raises(InvalidToken):
        auth_service.user_from_token(token, ip="-")
