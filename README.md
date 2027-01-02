# Life Platinum

Life Platinum is a private, self-hosted trophy board for real-life achievements. Pick an experience, decide what counts as completing it, and record the day it happened. Use the mobile web app, the REST API or an authorized MCP client.

[Quick start](#quick-start-with-docker-compose) · [Documentation](#documentation) · [Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md)

![Life Platinum dashboard with sample achievements and collection progress](docs/dashboard.png)

## How it works

Start with **New trophy** to save an achievement directly to **Uncategorized**. Every account has its own default collection. Opening the form from a specific collection selects that collection instead.

For a themed collection, try *Mountain trails*. Add a bronze trophy for your first sunrise hike, a silver trophy for completing three routes and a platinum trophy for finishing the collection. Confirm the sunrise hike yourself. The app unlocks the silver trophy when your count reaches three and awards platinum once all required trophies are complete.

- Group collections into optional seasons. Bonus trophies stay outside the platinum requirements.
- Keep a trophy secret until you unlock it. Add notes, links and dates to your journal, and correct mistakes with a recorded reason.
- Keep each account private. Export your board as JSON or restore it into an empty account.
- Run one application container with a persistent SQLite volume. PostgreSQL is optional. No cloud account, AI model or external identity provider is required for the web app.

## Quick start with Docker Compose

### Use the prebuilt image

The [GitHub Container Registry package](https://github.com/users/ale-saglia/packages/container/package/life-platinum) supports Linux on AMD64 and ARM64. For a new installation on macOS or Linux, start in an empty directory with Docker Compose, curl and OpenSSL.

```sh
mkdir life-platinum
cd life-platinum
umask 077
curl -fsSLo compose.yml https://raw.githubusercontent.com/ale-saglia/life-platinum/v0.3.0/compose.yml
printf 'LIFE_PLATINUM_IMAGE=ghcr.io/ale-saglia/life-platinum:0.3.0\n' > .env
printf 'SETUP_KEY=%s\n' "$(openssl rand -hex 32)" >> .env
docker compose up -d --no-build --pull always --wait
```

These commands pin both Compose and the image to [v0.3.0](https://github.com/ale-saglia/life-platinum/releases/tag/v0.3.0). To pull just the image, run `docker pull ghcr.io/ale-saglia/life-platinum:0.3.0`. The `latest` tag follows successful builds of `main`. Published commits are also available as `sha-<full commit SHA>`.

Before upgrading, [back up your data](docs/operazioni.md). Check the [release notes](CHANGELOG.md) for Compose changes and update the image tag in `.env`. Run `docker compose up -d --no-build --pull always --wait` in the same directory to keep the existing volume.

**Upgrading from v0.2.0?** No database schema change is required. After upgrading, open the app online on each device and wait for pending changes to sync. You can still browse, record progress and confirm unlocks offline. Creating, editing, archiving and correcting now require a connection. See the [offline upgrade guide](docs/offline.md#pending-changes-and-conflicts).

### Build from source

Alternatively, use Git, Docker Compose and OpenSSL in a **fresh checkout** on macOS or Linux. Leave `LIFE_PLATINUM_IMAGE` unset for local builds.

```sh
git clone https://github.com/ale-saglia/life-platinum.git
cd life-platinum
umask 077
cp .env.example .env
printf 'SETUP_KEY=%s\n' "$(openssl rand -hex 32)" >> .env
docker compose up -d --build --wait
docker compose ps
```

### Finish setup

1. Open [localhost:8000](http://localhost:8000) on the same machine. The address must match `PUBLIC_URL` exactly.
2. Copy the generated `SETUP_KEY` value from your private `.env` file into the setup form. Create the first administrator account with a password of at least 12 characters.
3. Remove the key from `.env` and run `docker compose up -d --no-build --wait` again. Your data stays in the volume. Public registration remains closed.
4. Choose **New trophy** (*Nuovo trofeo*) to add your first achievement or **Collections** (*Collezioni*) to create another collection. The screenshot above uses test data.

In **Profile**, administrators can create accounts. Each user can change their password, manage sessions and tokens, export data or delete their account. Changing a password revokes all local sessions and personal tokens. Deleting the only administrator disables account creation and does not reopen setup.

## Import and export JSON

Open **Profile → Export or import**. Choose the file type that matches your goal.

| File | Export includes | Import behavior |
| --- | --- | --- |
| [Goals only](examples/goals.json) | Active collections, seasons, unlock criteria, targets and trophy settings | Adds collections with all trophies locked, reusing an untouched, empty default collection when the details match. Existing collections and profile settings stay intact. Importing twice creates two copies. |
| [Full backup](examples/backup.json) | Profile preferences, all collections and trophies, archives, progress, notes, evidence and journal | Restores into an empty board and replaces profile preferences. Your login, permissions and credentials stay intact. |

Both files contain secret trophy details. Keep personal exports private. The examples on GitHub use fictional data. To try the examples, download the **raw** JSON file, pick the matching form and confirm the import. Use a separate test account for the full backup.

Both formats use version 1. The server validates the entire file before committing changes and creates new IDs for the signed-in user. The limit is 16 MiB per import. For a full instance, use the [database backup procedure](docs/operazioni.md).

## Local development

### Preview without Docker

From the repository root, use GNU Make and [uv](https://docs.astral.sh/uv/).

```sh
make preview
```

Open [127.0.0.1:8001](http://127.0.0.1:8001). On first use, copy the code from `.preview/setup-key` into the setup form. The command installs the locked dependencies, applies migrations and starts Uvicorn with Python auto-reload. Refresh the browser to see template and CSS edits. Press **Ctrl+C** to stop.

The preview uses its own SQLite database in `.preview/life.db`. It keeps your data between runs and leaves the Compose instance on port 8000 untouched. The preview binds to loopback, disables MCP and ignores the deployment database and setup key. Both preview files are excluded from Git. Use `make preview PREVIEW_PORT=8100` to change the port.

### Try the demo

Run `make demo` instead of `make preview` to explore a populated board at [127.0.0.1:8001](http://127.0.0.1:8001). Sign in as `demo` using the generated password in `.preview/demo-password`. The first run imports [examples/backup.json](examples/backup.json) into `.preview/demo.db`. Later runs keep your changes. The example contains three collections, eight trophies, a hidden bonus, a platinum unlock and a correction. The production image never loads these fixtures.

### Dev Container

With Docker running, open the repository in VS Code with the **Dev Containers** extension and select **Dev Containers: Reopen in Container**. The first build installs Python 3.13, uv, Git and GNU Make. The non-root `vscode` user runs `make setup` automatically. The virtual environment lives under `/home/vscode/.venv` so it stays separate from the host's Python environment.

Run `make check`, then `make demo` or `make preview` in the container terminal. Open [127.0.0.1:8001](http://127.0.0.1:8001) through the forwarded port. Keep port 8001 free on the host. Preview databases and keys live in the mounted workspace and survive container rebuilds. Run Docker Compose commands on the host. The development container has no Docker socket.

### Commands

| Command | Purpose |
| --- | --- |
| `make help` | List available targets |
| `make setup` | Install Python 3.13 and the locked development dependencies |
| `make preview` or `make dev` | Start the isolated preview |
| `make demo` | Start the isolated demo with sample data |
| `make test` | Run pytest on temporary SQLite |
| `make test ARGS="-k mcp"` | Run only the MCP tests |
| `make test-offline` | Run the [Chromium offline test](docs/offline.md#browser-test) with a disposable local server |
| `make test-postgres` | Run pytest against a dedicated PostgreSQL database |
| `make lint` | Check lint rules and formatting with Ruff |
| `make format` | Apply Ruff formatting |
| `make check` | Run lint, formatting checks and SQLite tests |
| `make up` | Build and start Compose using the deployment configuration |
| `make status` / `make logs` | Check service health or follow application logs |
| `make down` | Stop Compose and keep the data volumes |

For PostgreSQL tests, export `TEST_DATABASE_URL` pointing to an **empty, disposable PostgreSQL database**. The suite applies migrations and clears tables between tests. Never use a live database. CI runs `make check`, `make test-postgres` and `make test-offline` on every push and pull request.

## Configuration

| Variable | Default and behavior |
| --- | --- |
| `LIFE_PLATINUM_IMAGE` | Optional Compose image reference. Leave empty to build from source |
| `PUBLIC_URL` | `http://localhost:8000`. Exact origin without a path. HTTPS is required outside loopback |
| `PORT` | `8000` on 127.0.0.1. Update the local origin as well if you change the host port |
| `SETUP_KEY` | Empty. Generate a random secret before the first sign-in |
| `DATABASE_URL` | `sqlite:////data/life.db` in Docker. Also accepts `postgresql://…` |
| `MCP_ENABLED` | `false`. Set to `true` to enable authenticated Streamable HTTP at `/mcp` |
| `OAUTH_ISSUER`, `OAUTH_JWKS_URL`, `OAUTH_SUBJECTS` | Optional settings for a [remote MCP connection](docs/mcp.md) |

The container runs as UID 10001. Keep the database on persistent local storage. Before upgrades, follow the [backup and restore guide](docs/operazioni.md).

### Mobile and language support

To use the app from a phone, configure a reachable hostname, HTTPS and a [reverse proxy](docs/operazioni.md). In Safari on iPhone, choose **Share → Add to Home Screen**. On Android, use the browser’s install command. Saving changes requires JavaScript.

Life Platinum supports English and Italian. Setup and sign-in use the browser language with an English fallback. Existing accounts keep Italian. Change **Profile → Language → Save preferences** while connected. The selection applies to dates, numbers, messages and the offline board. Your content stays in its original language. [Translation guide](docs/progetto.md#translations).

### Offline access

On a trusted device, open the installed app while connected and choose **Profile → Offline access → Enable offline access**. Wait for the first sync. Reopen the app in airplane mode to try it. You can browse your board, log progress and confirm unlocks on existing trophies. Creating, editing, archiving and correcting need a connection. If the server is slow to start, the app opens your local board and retries in the background while you use it.

Pending changes live in this browser until the server confirms them. Reopen the app when connected to finish syncing. Resolve conflicts under **Pending changes**. Signing out removes the local copy, including unsent changes. Read the [offline guide](docs/offline.md) for privacy, recovery and testing.

The container checks `GET /health` without querying the database. Use `GET /ready` to check database access after deployment. No keep-alive service is needed.

### API and MCP

[OpenAPI](http://localhost:8000/openapi.json) describes the versioned REST API under `/api/v1`. Both REST and the 13 MCP tools use the same domain rules. Create a revocable personal token in **Profile → API and MCP tokens**. Start with read-only access. Enable writes only when you want a client to record achievements. An authorized external client can see the data returned by its tools.

## Documentation

- [Offline access](docs/offline.md) covers local storage, synchronization and conflict handling.
- [Operations](docs/operazioni.md) covers upgrades, backups, PostgreSQL, VPS hosting and TLS.
- [REST API and data portability](docs/api.md) includes authentication, curl examples, filters, corrections and imports.
- [MCP and OAuth](docs/mcp.md) covers Codex setup, tool permissions and the ChatGPT verification plan.
- [Architecture and testing](docs/progetto.md) describes the data model, domain rules, limitations and verification steps.
- [Agent instructions](AGENT.md) describe repository conventions.

## Project status

Life Platinum is an MVP for personal use and small trusted groups. It uses Python 3.13, FastAPI, Jinja, vanilla JavaScript, SQLAlchemy, Alembic and the official Python MCP SDK. End-to-end testing with remote ChatGPT and installation on physical iOS and Android devices are still pending. A public SaaS deployment needs further security, privacy, abuse prevention and recovery reviews.

## License

A license has not yet been selected.
