# Offline access

## Set up a trusted device

1. Open Life Platinum over HTTPS or localhost and sign in. If you use the Home Screen app, open it there.
2. Select **Profilo → Accesso offline → Attiva offline**. Wait until the control changes to **Disattiva e rimuovi la copia**.
3. Switch to airplane mode and reopen the app. Check that the board is visible. Changes appear under **Da sincronizzare** until confirmed.

Offline access is optional and specific to the browser and site address. It requires a service worker, Cache Storage, IndexedDB, Web Locks and secure random UUIDs. First sign-in and first sync need a working server.

## What you can do

Browse and search trophies, create and edit collections and trophies, archive items, record progress, confirm manual achievements and correct mistakes. The journal includes up to 100 recent events. Scores and platinum awards reflect the last confirmed server state. Sign-in, profile changes, secret editing, JSON transfers, REST clients and MCP require connectivity.

If a navigation takes more than 450 ms with a valid local copy, the app can show that copy while the server starts. Select **Apri online** to wait for a server-rendered page. The app syncs when opened, brought to the foreground or reconnected. Use **Sincronizza** to retry immediately. The browser may also run background sync. Reopen the app to finish if it was suspended or closed. Failed requests back off while the app is visible. Automatic retries stop after a successful sync. There is no scheduled keep-alive.

## Pending changes and conflicts

An edit is stored locally before sending. Commands run in order, so a new trophy can refer to a collection created offline. Each command has a stable key. The server saves the change and its receipt in one transaction. If a response is lost, the same key returns the existing receipt. The browser refreshes its snapshot before removing that command.

If another client changed the same item, sync pauses. Review the current server state and the local change under **Da sincronizzare**. Choose **Applica la mia modifica** to retry against that revision, or **Scarta modifica** to remove the pending operation and dependent changes. A rejected operation, for example a second active platinum, must be discarded and corrected. Later changes wait for that decision.

App updates replace only the cached public files. Pending changes stay on the device and sync after the update.

## Privacy and recovery

Cache Storage holds public assets and a generic page. IndexedDB holds the account snapshot and pending edits, without additional encryption. The snapshot masks locked secrets. Pending edits can contain private text, including new secrets. Anyone with access to this browser profile may be able to read it. Credentials, authenticated HTML pages and private exports stay out of these stores.

The app stops opening a snapshot when its session expires. A remote revocation becomes visible on the next authenticated request. Sign back in with the same account to resume pending work. Signing out, disabling offline access, changing the password or revoking the current session from this device removes its copy. Wait for sync first. Clearing browser data or losing device storage can destroy unsent work. Server backups and exports include only confirmed data.

## Browser test

On macOS or Linux, install Chromium once for the optional test runner, then run the test from the repository root.

```sh
uv run --locked --with playwright playwright install chromium
make test-offline
```

Set `CHROMIUM_PATH` to use an existing compatible executable. The test starts its own temporary SQLite database and server on loopback. It checks mobile and desktop layouts, offline navigation and editing, reconnection, a stalled server, lost responses, conflicts, app updates with pending changes and logout. It never uses a deployed account.

A failure saves a Playwright trace in `test-results/`. CI uploads it as the `offline-traces` artifact. Open it with `uv run --locked --with playwright playwright show-trace test-results/recovery.zip`. Set `CPU_SLOWDOWN=8` to reproduce timing problems of a slow machine.
