# Offline access

## Set up a trusted device

1. Open Life Platinum over HTTPS or localhost and sign in. If you use the Home Screen app, open it there.
2. Select **Profile → Offline access → Enable offline access**. Wait until the control changes to **Disable and remove copy**.
3. Switch to airplane mode and reopen the app. Check that the board is visible. Changes appear under **Pending changes** until confirmed.

Offline access is optional and specific to the browser and site address. It requires a service worker, Cache Storage, IndexedDB, Web Locks and secure random UUIDs. First sign-in and first sync need a working server.

Change **Profile → Language** while online. Save preferences before disconnecting. All languages share one public page. The browser caches the selected catalog on demand and records the language in the account snapshot. Older snapshots open in Italian.

## What you can do

Browse and search trophies, record progress and confirm manual achievements on trophies that already exist on the server. You can record progress on the same trophy several times before reconnecting. The journal includes up to 100 recent events. Scores and platinum awards reflect the last confirmed server state.

Creating, editing, archiving and correcting require a connection. So do sign-in, profile changes, JSON transfers, REST clients and MCP. Without a connection, the app says so instead of opening these forms. If the connection drops while a form is open, the app shows a message and keeps what you typed. Keep the page open and save again when the server is reachable. Reloading or closing the page discards the text. These changes go straight to the server after any pending progress.

If a navigation takes more than 450 ms with a valid local copy, the app can show that copy while the server starts. Forms for creating and editing wait up to five seconds before the app explains that they need a connection. Select **Open online** to wait longer for a server-rendered page. The app syncs when opened, brought to the foreground or reconnected. Use **Sync now** to retry immediately. The browser may also run background sync. Reopen the app to finish if it was suspended or closed. Failed requests back off while the app is visible. Automatic retries stop after a successful sync. There is no scheduled keep-alive.

## Pending changes and conflicts

Progress and unlocks are stored locally before sending. Commands run in order, so each update of a trophy builds on the previous one. Each command has a stable key. The server saves the change and its receipt in one transaction. If a response is lost, the same key returns the existing receipt. The browser refreshes its snapshot before removing that command.

If another client changed the same item, sync pauses. Review the current server state and the local change under **Pending changes**. Choose **Apply my change** to retry against that revision, or **Discard change** to remove the pending operation and dependent changes. A rejected operation, for example progress on an archived trophy, must be discarded. Later changes wait for that decision.

App updates replace only the cached public files. Pending changes stay on the device and sync after the update.

### Changes saved by an earlier version

Version 0.2.0 could also store creations, edits, archive changes and corrections offline. This version still sends and accepts them, in order and with the same conflict review. Until they sync, collections and trophies created offline appear only under **Pending changes**. You cannot record more progress on them before the server confirms them. Open the app online once on each device to empty its queue, because a later version may stop accepting these changes.

## Privacy and recovery

Cache Storage holds public assets and a generic page. IndexedDB holds the account snapshot and pending changes, without additional encryption. The snapshot masks locked secrets. Pending changes can contain private text, such as notes. Anyone with access to this browser profile may be able to read it. Credentials, authenticated HTML pages and private exports stay out of these stores.

The app stops opening a snapshot when its session expires. A remote revocation becomes visible on the next authenticated request. Sign back in with the same account to resume pending work. Signing out, disabling offline access, changing the password or revoking the current session from this device removes its copy. Wait for sync first. Clearing browser data or losing device storage can destroy unsent work. Server backups and exports include only confirmed data.

## Browser test

On macOS or Linux, install Chromium once for the optional test runner, then run the test from the repository root.

```sh
uv run --locked --with playwright playwright install chromium
make test-offline
```

Set `CHROMIUM_PATH` to use an existing compatible executable. The test starts its own temporary SQLite database and server on loopback. It creates an English trophy, changes to Italian, records progress offline and checks that one event survives reconnection and the language survives sign-in. It also checks mobile and desktop layouts, offline navigation, several updates of one trophy, forms that lose their connection, a stalled server, lost responses, conflicts, app updates with pending changes and logout. An upgrade scenario replays a full queue in the format saved by 0.2.0. It never uses a deployed account.

A failure saves a Playwright trace in `test-results/`. CI uploads it as the `offline-traces` artifact. Open it with `uv run --locked --with playwright playwright show-trace test-results/recovery.zip`. Set `CPU_SLOWDOWN=8` to reproduce timing problems of a slow machine.
