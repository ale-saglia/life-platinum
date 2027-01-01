from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

from app.config import DATABASE_URL

engine = create_engine(DATABASE_URL, hide_parameters=True, pool_pre_ping=True)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def sqlite_settings(db, _):
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")


@contextmanager
def transaction(write=False):
    with Session(engine, expire_on_commit=False) as db, db.begin():
        if engine.dialect.name == "sqlite":
            db.execute(text("BEGIN IMMEDIATE" if write else "BEGIN"))
        yield db
