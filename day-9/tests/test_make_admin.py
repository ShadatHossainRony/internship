"""The make_admin command: the second entry point, using the same repository as the API."""

from contextlib import nullcontext

from app.make_admin import make_admin


def test_make_admin_promotes_an_existing_user(db, member, monkeypatch):
    monkeypatch.setattr("app.make_admin.SessionLocal", lambda: nullcontext(db))
    assert make_admin(f" {member.email.upper()} ")
    assert member.role == "admin"
    assert not make_admin("nobody@example.com")
