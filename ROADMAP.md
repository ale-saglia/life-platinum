# Life Platinum roadmap

The next priority is the mobile experience on real devices. Life Platinum will remain self-hosted first, with one application container, a REST API and optional MCP access.

See the [changelog](CHANGELOG.md) for release history. Future version numbers are proposed milestones.

## Released · [v0.3.0 · Internationalization & Offline Reliability](https://github.com/ale-saglia/life-platinum/releases/tag/v0.3.0)

- Choose English or Italian at setup or in your profile. The app uses that language online and offline, including dates, numbers and conflict messages. Existing accounts keep Italian.
- Browse, record progress and confirm unlocks on existing trophies offline. Creating, editing, archiving and correcting require a connection. [Pending changes from v0.2.0](docs/offline.md#pending-changes-and-conflicts) still sync.
- Read the [project guides](README.md#documentation) in English. Automated checks cover missing translations, switching languages and [offline upgrades](scripts/check_offline.py).

## Released · [v0.2.0 · Offline & Self-Hosting](https://github.com/ale-saglia/life-platinum/releases/tag/v0.2.0)

| Area | Features introduced |
| --- | --- |
| Core MVP | Create collections and trophies, track progress, import and export JSON, and connect REST or MCP clients. |
| Self-hosting | Install a [prebuilt image](README.md#use-the-prebuilt-image) for AMD64 or ARM64 with Docker Compose and SQLite or PostgreSQL. |
| Offline access and sync | Enable a [local copy](docs/offline.md) on a trusted device, record changes while disconnected or waiting for the server, and resolve conflicts after reconnecting. |

## Next · v0.4.0 · Mobile experience

- [ ] Simplify navigation between the dashboard, collections and trophy details on small screens.
- [ ] Make progress, pending changes and conflict resolution easier to find and use on a phone.
- [ ] Test installation, offline launch, suspension, reopening and synchronization on physical iOS and Android devices.

## Further priorities

| Priority | Goal | Next step |
| --- | --- | --- |
| P1 | Remote MCP integration | Complete the [ChatGPT verification plan](docs/mcp.md), including permissions and explicit confirmation of manual achievements. |
| P2 | Statistics | Show progress and unlocks over time with date filters. |
| P2 | Collection templates | Offer reusable collections through the existing [goals import format](examples/goals.json). |
| P3 | SaaS readiness | Plan onboarding, account management and recovery. Review security, privacy and abuse prevention before opening public registration. |
