# Life Platinum

Keep the private trophy board installable with one image and no cloud dependencies. Use Jinja, CSS and vanilla JavaScript. Avoid penalties, streaks and financial incentives.

- Read README.md and docs/ before changing contracts. Use Python 3.13 and uv. Commit uv.lock and Alembic revisions.
- Keep project documentation in English. Use the [shared catalogs](docs/progetto.md#translations) for all user-facing strings. The public cache version follows the content of app/static and the offline shell. List new cached files in app/static/sw.js.
- Centralize rules in app/domain.py. Scope all reads and writes to the authenticated user. Test cross-account identifiers and secret masking in MCP and history.
- Require explicit confirmation for manual achievements. Never infer achievements from intentions or seed personal examples in an installed instance.
- Run `uv run pytest`, `uv run ruff check .` and `uv run ruff format --check .`. Only use an empty disposable PostgreSQL database for tests. Check mobile and desktop layouts and run `make test-offline` for UI changes.
- Keep tests and documentation current. Never publish credentials, personal exports, logs, backups or environment files.
