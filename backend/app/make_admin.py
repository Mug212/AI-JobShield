"""Give an existing account the admin role: python -m app.make_admin you@mail.com

This is a server command on purpose. No web request can ever create an admin.
"""
import sys

from sqlalchemy import select

from .db import Session, User

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m app.make_admin you@mail.com")
    with Session() as db:
        user = db.scalar(select(User).where(User.email == sys.argv[1].lower()))
        if not user:
            sys.exit("No account with that email. Register in the app first.")
        user.role = "admin"
        db.commit()
        print(f"{user.email} is now an admin.")
