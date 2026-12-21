"""People who log in to Move besides the admin, whose name and password are in .env."""

from datetime import datetime

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression, func

from move.db.base import Base


class User(Base):
    """A login for someone who imports their own Sports Tracker accounts.

    The admin creates the user with a temporary password; the user chooses a new one at the
    first login. Without `can_see_all` the user sees only the workouts of their own accounts.
    With `map_and_plans_only` the user has no accounts of their own and sees only the map (with
    the workouts of everyone) and the plans: no workouts list, analyses or competition.
    The username is stored in lower case, so 'Piet' and 'piet' are the same user.
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    can_see_all: Mapped[bool] = mapped_column(server_default=expression.false())
    map_and_plans_only: Mapped[bool] = mapped_column(server_default=expression.false())
    must_change_password: Mapped[bool] = mapped_column(server_default=expression.true())
    # Goes up with every new password; a session cookie with an older number is logged out.
    session_version: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
