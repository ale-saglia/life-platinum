# HTTP API v1

See the generated [OpenAPI schema](http://localhost:8000/openapi.json). Prefix all paths below with `/api/v1`. Bodies are JSON. Application errors include a localized `detail` and a language-independent `code`. Use HTTP status codes for authentication (401), permission or CSRF failures (403), unavailable or unowned resources (404), conflicts (409), stale revisions (412), oversized bodies (413), validation (422) and rate limits (429).

## Identity

Create a personal token in **Profile → API and MCP tokens**. Save it immediately in a secret manager. A read token allows ordinary queries. A write token adds board changes. Tokens last 1 to 365 days and can be revoked. The server determines ownership. Future native clients can use the JSON API without cookies or HTML and will need an appropriate login flow such as OIDC with PKCE.

The PWA calls `POST /setup` once, then `POST /login` with `login` and `password`. Cookie-based writes, including setup and login, require `X-Life-CSRF: 1` and a matching Origin when supplied. Browser sessions last 30 days. Private operations require an interactive session even when a write token is available.

| Path | Operation |
| --- | --- |
| `GET /me` | Current profile |
| `PATCH /me`, `DELETE /me` | Update preferences or delete with password and the literal confirmation `ELIMINA` |
| `POST /users` | Create an account as administrator |
| `POST /password`, `POST /logout` | Change password or sign out |
| `POST /tokens`, `GET /credentials`, `DELETE /credentials/{id}` | Issue, list or revoke credentials |
| `GET /achievements/{id}/manage` | Private view revealing secrets |
| `GET /export`, `POST /import` | Private transfers |

Setup accepts an optional `language`. If omitted, the server uses Accept-Language with English fallback. Accounts created by administrators default to the administrator’s language. Send `display_name` and optional `timezone` and `language` (`en` or `it`) to update a profile. Omitted preferences stay unchanged.

## PWA synchronization

Both endpoints require a browser session. The PWA sends `X-Life-Account` to detect account changes across tabs. The session establishes identity.

- `GET /offline` returns the account ID, session expiration, language, time zone, collections and trophies with revisions, statistics and up to 100 recent events. Locked secrets stay masked.
- `POST /offline` applies one operation. Send `account`, `key`, `kind` and `data` as specified in OpenAPI. Include `id` and the last known revision in `base` for existing resources. Use the same key in `data.idempotency_key` for progress, unlocks and corrections.
- The web app sends only `progress` and `unlock`. The other kinds remain for queues saved by version 0.2.0 and may be removed in a later version. Use the regular endpoints for new integrations.
- An identical retry returns the original ID and revision with `replayed: true`. Reusing a key for another operation returns 409. A stale revision returns 412 and requires user review.

## Board

```sh
# Bash. Enter the token without writing it into shell history.
read -rs LIFE_TOKEN
api=http://localhost:8000/api/v1
curl -fsS -H "Authorization: Bearer $LIFE_TOKEN" "$api/me"
curl -fsS -H "Authorization: Bearer $LIFE_TOKEN" "$api/collections" \
  --json '{"name":"Mountain trails","season":"2027","icon":"peak"}'
```

Every account has an active, renameable default collection with `is_default: true`. Omit `collection_id` in `POST /achievements` or the MCP tool `create_achievement` to use it. For another collection, replace COLLECTION_ID with its ID. Use a fresh key for each real activity.

```sh
curl -fsS -H "Authorization: Bearer $LIFE_TOKEN" "$api/achievements" \
  --json '{"collection_id":"COLLECTION_ID","title":"Three hikes","criterion":"Complete three hikes","rarity":"silver","type":"count","target":3}'
curl -fsS -H "Authorization: Bearer $LIFE_TOKEN" "$api/achievements/TROPHY_ID/progress" \
  --json '{"delta":1,"idempotency_key":"hike-001","note":"Around the lake"}'
```

- List and create with GET and POST on `/collections` and `/achievements`. Append `/{id}` for GET and PATCH. Send `{"archived":true}` to archive or false to restore. Trophy type and collection are fixed.
- Lists return `items`, `total`, `offset` and `limit` (default 50, maximum 100). Both accept `season` and `archived`. Trophy filters also include `collection_id`, `q`, `rarity` (bronze, silver, gold, platinum), `status` (locked, in_progress, unlocked) and `year` of achievement.
- POST to `/achievements/{id}/progress` with positive `delta` or an increasing absolute `value`. Use `/unlock` with `confirmed: true`. Use `/corrections` with `confirmed: true`, a reason in `note` and corrected `value` (0 or 1 for manual trophies). You can revoke platinum only when its requirements are no longer met.
- All three accept `occurred_on` (YYYY-MM-DD), `note` and an HTTP(S) `evidence_url`. Each requires an `idempotency_key` of 8–128 characters, unique per account. Repeating an operation returns current state. Reusing the key for another operation returns 409. The server sets the source.
- `GET /history` accepts `achievement_id` and `unlocks_only`. `GET /stats` summarizes active trophies by rarity and season.

## Data portability

Both formats use version 1 and include secrets in plain text. Import only trusted files through a browser session. Imports remap IDs and references to the signed-in account and roll back on error. Use new keys for new events. The HTTP limits are 128 KiB per ordinary request and 16 MiB per import. For larger transfers, use a [database backup](operazioni.md).

- `GET /export` and `POST /import` use the [full backup](../examples/backup.json) with profile preferences, collections, achievements and history, including archives and notes. Credentials, login, roles and owner identity stay separate. Restore requires an empty board, which may contain the untouched empty default collection. Use `make demo` to try the example in a dedicated database.
- `GET /export/goals` returns [goals](../examples/goals.json) with `version: 1`, `kind: "goals"` and `collections`, each containing an `achievements` array. Archived items, IDs, preferences, progress and events are excluded.
- `POST /import/goals` adds new collections with all trophies locked. The empty untouched default is reused when its attributes match. Repeated imports create copies. Success returns 201 with updated statistics. Extra fields such as `owner_id`, earned results or multiple platinum trophies in one collection invalidate the file.
