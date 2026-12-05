"""FastAPI dependencies shared by the routers."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from move.db.session import get_session

DatabaseSession = Annotated[Session, Depends(get_session)]
