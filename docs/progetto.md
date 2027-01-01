# Architecture and testing

One ASGI process, one image and one database per instance. Jinja renders the online pages. JavaScript sends changes to the JSON API. REST and MCP call the same Board methods. The PWA also works with MCP disabled.

| Module | Responsibility |
| --- | --- |
| `app/config.py`, `app/db.py`, `app/models.py` | Environment, transactions, schema and constraints |
| `alembic/versions` | Reproducible migrations |
| `app/auth.py` | Identity, Argon2id passwords, HttpOnly cookies, tokens and OAuth mapping |
| `app/domain.py`, `app/schemas.py` | Rules, filters, serialization and validation |
| `app/portability.py`, `app/backup.py` | Personal transfers and SQLite backups |
| `app/api.py`, `app/mcp.py`, `app/web.py` | REST, MCP and web pages |
| `app/templates`, `app/static` | Shared forms, styles, icons, offline rendering and service worker |
| `app/i18n.py`, `app/static/i18n.js` | Language selection, formatting and translation catalogs |

IDs are random UUIDs. Private queries filter by owner. Composite foreign keys prevent cross-account links. SQLite serializes writes with BEGIN IMMEDIATE. PostgreSQL locks the account row for writes. Each idempotency key is unique per owner. Progress, events and platinum checks share a transaction.

## Domain rules

- Board totals include all active trophies. Platinum requires at least one active, required, non-platinum trophy. A collection can have only one active platinum.
- The platinum date is the last required achievement date. Editing or archiving a requirement may unlock platinum. New requirements preserve previous unlocks. Record a correction with a reason to fix mistakes.
- Progress is an integer. Reaching the target unlocks the trophy. Corrections set an absolute value. Manual achievements require confirmation.
- Experience dates are calendar days in the account time zone. Recording times use UTC with a Z suffix and appear in local time in the UI. The journal sorts by recording time. Seasons are optional labels without resets.
- Locked secrets still show rarity, type and counts. Ordinary views hide the title, description, criterion, icon, notes and evidence. Search skips hidden text. The private editor and exports reveal secrets.

## Translations

The browser’s preferred supported language determines the initial setup and sign-in screens. The fallback is English. A signed-in account uses its stored language. Existing accounts and older offline snapshots retain Italian. Changing language leaves names, notes, dates, numeric values and revisions intact. The default collection gets a name when created and remains editable.

Python and Jinja read the same [JSON catalogs](../app/static/locales/) that JavaScript loads on demand. A single public `/offline` shell contains placeholders. The browser fills text and attributes, including nested form templates, before rendering user content. The local snapshot identifies the language. Pending errors use message keys so the browser can display them in the current language.

To add a language, extend `Language` in `app/schemas.py`, copy the English catalog to the new language code, translate every value including `nativeName`, and check the date, time and number formats. Run `make check` to verify catalog parity and referenced keys. Add browser coverage for the new language. Keep API field names, enum values, dates and MCP tool names stable.

## Offline mode

The service worker caches public resources and a single generic page. Private snapshots require explicit opt-in. The server reuses Board operations in `app/offline.py` and commits each receipt with its change. The browser queues only progress and unlocks. Other board changes use the REST API and need a connection. The remaining command kinds in `app/offline.py`, the provisional ID handling in `sync.js` and the display of pending edits in `local-view.js` exist only for queues saved by 0.2.0. Remove them together. `public_version` in `app/web.py` hashes every file in `app/static` and the rendered `/offline` shell. The hash names the cache, versions script and style URLs, and is written into `/sw.js`, so any content change installs a new worker. Activation replaces only public caches. Snapshots and pending changes stay in IndexedDB. Keep the scripts in the base template and the asset list in the service worker in sync. See the [offline guide](offline.md) for storage and recovery.

## Verification

Run `uv sync --locked` and `make check`. Tests use temporary SQLite files. For PostgreSQL, point `TEST_DATABASE_URL` at an **empty, disposable database** and run `make test-postgres`. Tests migrate the database and clear tables between runs. CI checks both engines and runs `make test-offline` before publishing an image.

For a migration, update the models, run `uv run alembic revision --autogenerate -m name`, review the upgrade and downgrade, then run `uv run alembic upgrade head` and `uv run alembic check` on a development database.

On an isolated instance, create an account, a collection, every rarity and a secret. Check filtering, progress, corrections, history, archiving and restoration. Repeat after restarting the container. Run [the browser test](offline.md#browser-test) for mobile and desktop layouts, language switching, offline storage, slow startup and conflicts. See the [remote MCP test plan](mcp.md).

## MVP limits

Statistics and exports process a personal board in memory. Rate limiting is per process, by IP and login with a total per IP. Operators manage OAuth mappings and protect files, databases and backups. Email recovery, payments, social features, native apps, attachments and external automations are outside this MVP.
