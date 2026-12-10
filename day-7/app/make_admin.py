"""Makes an existing user an admin: uv run python -m app.make_admin alice@example.com

The first admin can't come from the API (there is no admin yet to approve it), so it is set by
someone with access to the server and its database.
"""

import sys

from sqlalchemy import select

from app.database import SessionLocal
from app.models import User


def make_admin(email: str) -> bool:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.strip().lower()))
        if user is None:
            return False
        user.role = "admin"
        db.commit()
        return True


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m app.make_admin <email>")
    if not make_admin(sys.argv[1]):
        sys.exit(f"No user with email {sys.argv[1]}")
    print(f"{sys.argv[1]} is now an admin")
