"""Start the development server with a private SQLite database."""

import argparse
import os
import secrets
from pathlib import Path

from alembic.config import Config

from alembic import command


def private_key(path):
    if not path.exists():
        with path.open("x") as f:
            f.write(secrets.token_hex(32) + "\n")
    return path.read_text().strip()


def seed_demo(password):
    # Import the app only after selecting the isolated demo database.
    from app.auth import create
    from app.db import transaction
    from app.domain import Board
    from app.models import Installation
    from app.portability import Backup, restore
    from app.schemas import Account

    with transaction(write=True) as db:
        if db.get(Installation, 1):
            return
        data = Backup.model_validate_json(Path("examples/backup.json").read_bytes())
        db.add(Installation(id=1))
        user = create(db, Account(login="demo", display_name="Demo", password=password), admin=True)
        restore(Board(db, user, "web"), data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    os.umask(0o077)
    directory = Path(".preview")
    directory.mkdir(exist_ok=True)
    file = directory / ("demo.db" if args.demo else "life.db")
    key = directory / ("demo-password" if args.demo else "setup-key")
    secret = private_key(key)
    origin = f"http://127.0.0.1:{args.port}"
    os.environ.update(
        PUBLIC_URL=origin,
        DATABASE_URL=f"sqlite:///{file}",
        SETUP_KEY="" if args.demo else secret,
        MCP_ENABLED="false",
        OAUTH_ISSUER="",
        OAUTH_JWKS_URL="",
        OAUTH_SUBJECTS="{}",
    )
    command.upgrade(Config("alembic.ini"), "head")
    if args.demo:
        seed_demo(secret)
        print(f"Sign in as demo with the initial password from {key}")
    else:
        print(f"First-run key in {key}")
    print(f"Preview at {origin} • Ctrl+C to stop", flush=True)
    os.execlp(
        "uvicorn",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(args.port),
        "--reload",
        "--reload-dir",
        "app",
        "--no-access-log",
        "--no-proxy-headers",
    )


if __name__ == "__main__":
    main()
