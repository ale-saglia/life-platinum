# Changelog

This file records user-facing changes to Life Platinum. It follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.3.0] - 2027-01-02

**Internationalization & Offline Reliability** brings English and Italian to the web app and simplifies offline use.

### Added

- Choose English or Italian during setup or in your profile. Existing accounts keep Italian. Dates, numbers, notifications and conflict messages follow the selected language online and offline.
- Load only the requested translation catalog for a single shared offline page. The account snapshot includes the language and application errors include a stable code.
- Read the project guides in English. The browser test now covers switching languages and replaying offline progress.

### Changed

- Offline access now covers browsing, progress and unlocks on trophies that already exist on the server. Creating, editing, archiving and correcting need a connection. The app explains this when offline and keeps the text in an open form if the connection drops.
- Changes already saved offline by 0.2.0, including creations, edits and corrections, still sync after the update. Open the app online once on each device, because a later version may stop accepting them.

### Fixed

- Keep active offline forms intact when a synchronization attempt cannot reach the server.
- Updates that only change styles, scripts or translations now reach installed browsers. Pending offline changes are kept.
- Conflicts under **Pending changes** always show the latest server state, and a background refresh no longer swallows a click on **Apply my change**.

### Security

- Sign-in attempts are limited to 60 per minute per IP across all usernames, in addition to 15 per IP and username.

### Installation and upgrades

Follow the [Docker Compose guide](https://github.com/ale-saglia/life-platinum/blob/v0.3.0/README.md#quick-start-with-docker-compose) or use the [standalone Compose file](https://github.com/ale-saglia/life-platinum/releases/download/v0.3.0/compose.yml) with `ghcr.io/ale-saglia/life-platinum:0.3.0`. Sync each device and [back up the database](docs/operazioni.md) before upgrading. Keep the existing Compose project, volumes and configuration. No new database migration is required. REST and JSON transfers remain at version 1.

### Known limitations

Mobile layouts and offline sync have been tested in Chromium. Physical iOS and Android testing and end-to-end verification with remote ChatGPT are still pending.

## [0.2.0] - 2027-01-01

**Offline & Self-Hosting** is the first public release. It includes the original MVP and offline synchronization.

### Added

- Organize trophies into collections and seasons, or save them directly to *Non categorizzati*. Record progress, confirm manual achievements and correct mistakes in the journal.
- Install the Italian PWA and enable offline access on trusted devices. Pending changes survive a reload, retry safely and pause for review when edits conflict.
- Import goals or restore a full board from JSON. Try the [sample files](examples/) with a separate account.
- Connect clients through the REST API or 13 optional MCP tools with read and write permissions.
- Run one application container with SQLite or PostgreSQL. Prebuilt Linux images support AMD64 and ARM64. Use `/health` for liveness and `/ready` to check database access.
- Develop in a Dev Container or use Make to run the preview, seeded demo, database tests and offline browser checks.

### Installation and upgrades

For a new installation, follow the [Docker Compose guide](https://github.com/ale-saglia/life-platinum/blob/v0.2.0/README.md#quick-start-with-docker-compose). The image is `ghcr.io/ale-saglia/life-platinum:0.2.0`.

If you already run a development build, sync pending changes and [back up the database](docs/operazioni.md) before upgrading. Keep the same Compose project and volumes. The container applies migrations at startup. The REST API and JSON formats remain at version 1.

### Known limitations

The interface is in Italian. Reopen the PWA while connected to finish syncing if the browser suspends it. Testing on physical iOS and Android devices and end-to-end verification with remote ChatGPT are still pending.

[Unreleased]: https://github.com/ale-saglia/life-platinum/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/ale-saglia/life-platinum/releases/tag/v0.3.0
[0.2.0]: https://github.com/ale-saglia/life-platinum/releases/tag/v0.2.0
