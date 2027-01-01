"""Consistent backup and offline restore for a local SQLite database."""

import argparse
import sqlite3
from pathlib import Path

from sqlalchemy.engine import make_url

from app.config import DATABASE_URL


def copy_db(source: Path, destination: Path):
    if source.resolve() == destination.resolve():
        raise ValueError("Origine e destinazione coincidono")
    src = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        if (
            src.execute("PRAGMA integrity_check").fetchone() != ("ok",)
            or not src.execute("SELECT version_num FROM alembic_version").fetchone()
        ):
            raise ValueError("Database non valido")
        dst = sqlite3.connect(destination)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["save", "restore"])
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    url = make_url(DATABASE_URL)
    if url.get_backend_name() != "sqlite" or not url.database:
        parser.error("Solo SQLite locale")
    db = Path(url.database)
    if args.action == "save":
        args.file.touch(mode=0o600, exist_ok=False)
        copy_db(db, args.file)
    else:
        copy_db(args.file, db)
