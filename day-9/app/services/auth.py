import logging

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import EmailAlreadyRegistered, InvalidCredentials, InvalidToken
from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    hash_password,
    read_access_token,
    verify_password,
)
from app.db.models import User
from app.repositories.user import UserRepository
from app.schemas.auth import Token
from app.schemas.user import UserRegister

# Audit log: ids and IPs only, never passwords, tokens, hashes or emails.
audit = logging.getLogger("app.audit")


class AuthService:
    """Registration, login and turning a token back into a user."""

    def __init__(self, db: Session, users: UserRepository, settings: Settings) -> None:
        self.db = db
        self.users = users
        self.settings = settings

    def register(self, data: UserRegister) -> User:
        # A clear message for the usual case. The unique constraint still catches two requests
        # that pass this check at the same time.
        if self.users.get_by_email(data.email):
            raise EmailAlreadyRegistered()
        # Only the hash is stored. UserRead has no password field, so it is never returned.
        user = User(
            **data.model_dump(exclude={"password"}), password_hash=hash_password(data.password)
        )
        self.users.add(user)
        self.db.commit()
        self.db.refresh(user)
        audit.info("user_registered user=%s", user.id)
        return user

    def login(self, email: str, password: str, ip: str) -> Token:
        """The same error for an unknown email and a wrong password."""
        user = self.users.get_by_email(email.strip().lower())
        # Failed logins log the IP only: the submitted email is personal data, and people
        # sometimes type their password into the email field.
        if user is None or user.deleted_at is not None:
            verify_password(password, DUMMY_HASH)  # same work as a real check
            audit.warning("login_failed ip=%s", ip)
            raise InvalidCredentials()
        valid, new_hash = verify_password(password, user.password_hash)
        if not valid:
            audit.warning("login_failed ip=%s", ip)
            raise InvalidCredentials()
        if new_hash:  # the hash settings were raised since this password was stored
            user.password_hash = new_hash
            self.db.commit()

        audit.info("login_ok user=%s ip=%s", user.id, ip)
        return Token(
            access_token=create_access_token(user.id, self.settings),
            expires_in=self.settings.access_token_expire_minutes * 60,
        )

    def user_from_token(self, token: str, ip: str) -> User:
        try:
            user_id = read_access_token(token, self.settings)
        except InvalidToken as error:
            # The reason (expired, bad signature...) is logged; the client only gets a 401.
            audit.warning("invalid_token reason=%s ip=%s", error.reason, ip)
            raise
        # The token is only a claim: the user must still exist.
        user = self.users.get(user_id)
        if user is None or user.deleted_at is not None:
            raise InvalidToken()
        return user
