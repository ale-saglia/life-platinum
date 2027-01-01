# Installation and operations

## Startup and upgrades

The app service runs `alembic upgrade head` before starting Uvicorn.

- `GET /health` checks the HTTP process and returns `{"ok":true}`. Docker uses it periodically without touching the database.
- `GET /ready` checks database access and reads installation and synchronization tables. Use the origin configured in `PUBLIC_URL`. Database failures return 503. This check can wake a suspended database. Use it after deployment or for diagnostics.

Allow an idle server to wake on demand. The [offline copy](offline.md) lets users keep working during startup without keep-alive requests. Preserve the `X-Life-Platinum` response header and respect `Cache-Control: no-store` in the proxy. REST and MCP clients need a reachable server.

```sh
docker compose ps
docker compose logs --tail=50 app
docker compose exec app alembic current
```

Back up and verify the database before upgrading. Keep the same Compose directory and project name to reuse volumes.

- **Prebuilt image** — Follow the [installation guide](../README.md#use-the-prebuilt-image). With `LIFE_PLATINUM_IMAGE=ghcr.io/ale-saglia/life-platinum:latest` in .env, run `docker compose up -d --no-build --pull always --wait app`. You can pin a published digest or `sha-<full SHA>`. Check the release notes for changes to compose.yml.
- **Source build** — Leave LIFE_PLATINUM_IMAGE empty, run `git pull --ff-only`, then `docker compose up -d --build --wait`.

To roll back, restore the database snapshot with its matching source or image. `docker compose down` retains volumes. Adding `-v` destroys them.

## SQLite

Use persistent local storage, one replica and one process. Keep SQLite off NFS and SMB. The default volume supports UID 10001. A bind mount must provide a private directory writable by that UID.

Use the SQLite online backup API with a fresh filename for each backup. The file contains private data for **all** users, password hashes and revocable credentials. Encrypt stored copies and keep a copy off the host.

```sh
umask 077
mkdir -p backups
file="life-$(date +%Y%m%d-%H%M%S).db"
docker compose exec -T app python -m app.backup save "/data/$file"
docker compose cp "app:/data/$file" "backups/$file"
chmod 600 "backups/$file"
```

Test backups periodically on a separate instance. Include the copy left on the volume in backup rotation. Save the current state and **stop the app** before restoring. This procedure replaces the entire database with the selected file. The container process must be able to read it. Streaming via stdin avoids host permission issues.

```sh
docker compose stop app
docker compose run --rm -T --no-deps app sh -c 'umask 077 && cat > /tmp/restore.db && python -m app.backup restore /tmp/restore.db' < "backups/$file"
docker compose up -d --wait
```

The restore tool verifies source integrity and the presence of an Alembic revision. Check accounts, totals and journal entries afterwards. Consider revoking sessions or tokens that restoration may have reactivated.

## Optional PostgreSQL

Generate a hexadecimal password with `openssl rand -hex 32`. Put the same value in both places in .env. Percent-encode reserved characters in the URL if using another password format.

```dotenv
POSTGRES_PASSWORD=<secret>
DATABASE_URL=postgresql://life:<secret>@db:5432/life
```

```sh
docker compose --profile postgres up -d --wait db
docker compose --profile postgres up -d --build --wait app
```

For prebuilt images replace `--build` with `--no-build --pull always` in the second command.

The profile uses PostgreSQL 17 with no published ports. Changing the URL leaves existing data behind. Transfer each board via JSON and recreate accounts and credentials separately. For external PostgreSQL, omit the profile and configure TLS and network access controls.

To back up and restore into a dedicated **empty** database, start the database service first and keep the app stopped during restore.

```sh
umask 077
docker compose --profile postgres exec -T db pg_dump -U life -Fc life > life.dump
# On the empty destination
docker compose --profile postgres exec -T db pg_restore -U life -d life --no-owner --exit-on-error --single-transaction < life.dump
docker compose --profile postgres up -d --wait app
```

## VPS or homelab with HTTPS

Use the same Compose project with persistent storage and DNS. Set `PUBLIC_URL=https://life.example.org` with your own domain. Preserve the Host header. This Caddy example keeps remote MCP disabled.

```caddyfile
life.example.org {
    respond /mcp* 404
    reverse_proxy 127.0.0.1:8000
}
```

Remove the respond rule only when exposing authenticated MCP. For ChatGPT, configure the [resource server](mcp.md) first. Use a certificate trusted by your devices on private networks. Expose only the proxy. Limit incoming traffic per real client address. Exclude Authorization headers, cookies, bodies and search queries from logs.

Login permits 15 attempts per minute per IP and username pair, and 60 per minute per IP across all usernames. Password changes and account deletion count towards the same limits. Setup permits 15 per minute by IP alone. The app ignores X-Forwarded-For because clients can supply it. Behind a generic proxy all users can appear to share an IP and its total, so one client can temporarily block sign-in for everyone. Limit traffic per real client address at the proxy. A third party who knows a username can still trigger a temporary block for that name.

On Render, the platform supplies `RENDER=true` and the app reads CF-Connecting-IP. Cloudflare sets this header on public traffic and [rejects requests already containing it](https://render.com/articles/host-pocketbase-on-render). IPv6 clients are grouped by /64. Private Render traffic bypasses Cloudflare and can spoof the header. Run only trusted services on that network. Leave RENDER unset elsewhere.

Protect .env with mode 600. Anyone controlling Docker or the disk can read instance data. Keep full docker compose config output private. On a container host, use the same image with persistent /data storage or PostgreSQL and pass settings through the environment.
