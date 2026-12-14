"""UserService rules, tested directly: no HTTP, no database."""

import uuid

import pytest

from app.core.exceptions import (
    CannotChangeOwnRole,
    EmailAlreadyRegistered,
    PermissionDeniedError,
    UserNotFound,
    UserOwnsProjects,
)
from app.schemas.user import UserUpdate


def test_admin_lists_users_a_page_at_a_time(user_service, admin, make_user):
    others = [make_user() for _ in range(3)]
    assert user_service.list_users(admin, 0, 10) == [admin, *others]
    assert user_service.list_users(admin, 1, 2) == others[:2]


def test_member_cant_list_users(user_service, member, caplog):
    with pytest.raises(PermissionDeniedError):
        user_service.list_users(member, 0, 10)
    assert f"access_denied user={member.id} reason=admin_only" in caplog.text


def test_member_reaches_only_their_own_account(user_service, member, admin):
    assert user_service.get_user(member, member.id) is member
    for user_id in (admin.id, uuid.uuid4()):
        with pytest.raises(PermissionDeniedError):  # also for a missing id: ids can't be probed
            user_service.get_user(member, user_id)


def test_admin_reaches_any_account(user_service, member, admin):
    assert user_service.get_user(admin, member.id) is member
    with pytest.raises(UserNotFound):
        user_service.get_user(admin, uuid.uuid4())


def test_update_changes_only_the_sent_fields(user_service, session, member):
    username = member.username
    updated = user_service.update_user(member, member.id, UserUpdate(full_name="New Name"))
    assert updated.full_name == "New Name" and updated.username == username
    session.commit.assert_called_once()
    session.refresh.assert_called_once_with(member)


def test_update_to_a_taken_email_changes_nothing(user_service, session, member, admin):
    with pytest.raises(EmailAlreadyRegistered):
        user_service.update_user(member, member.id, UserUpdate(email=admin.email))
    assert member.email != admin.email
    session.commit.assert_not_called()


def test_sending_your_own_email_is_not_a_conflict(user_service, member):
    assert user_service.update_user(member, member.id, UserUpdate(email=member.email)) is member


def test_delete_removes_the_user(user_service, users, session, member, caplog):
    user_service.delete_user(member, member.id)
    assert users.get(member.id) is None
    session.commit.assert_called_once()
    assert f"user_deleted by={member.id} user={member.id}" in caplog.text


def test_project_owner_cant_be_deleted(user_service, users, session, member):
    users.project_owners.add(member.id)
    with pytest.raises(UserOwnsProjects):
        user_service.delete_user(member, member.id)
    assert users.get(member.id) is member
    session.commit.assert_not_called()


def test_admin_changes_another_users_role(user_service, session, member, admin, caplog):
    assert user_service.change_role(admin, member.id, "admin").role == "admin"
    session.commit.assert_called_once()
    assert f"role_changed by={admin.id} user={member.id} role=admin" in caplog.text


@pytest.mark.parametrize(
    "actor, target, error",
    [
        ("member", "member", PermissionDeniedError),
        ("member", "admin", PermissionDeniedError),
        ("admin", "admin", CannotChangeOwnRole),
        ("admin", None, UserNotFound),
    ],
)
def test_refused_role_changes_change_nothing(request, user_service, session, actor, target, error):
    actor = request.getfixturevalue(actor)
    target_id = request.getfixturevalue(target).id if target else uuid.uuid4()
    role_before = actor.role
    with pytest.raises(error):
        user_service.change_role(actor, target_id, "member" if actor.role == "admin" else "admin")
    assert actor.role == role_before
    session.commit.assert_not_called()
