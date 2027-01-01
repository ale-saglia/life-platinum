# Life Platinum roadmap

The next priority is the mobile experience on real devices. Life Platinum will remain self-hosted first, with one application container, a REST API and optional MCP access.

See the [changelog](CHANGELOG.md) for release history. Future version numbers are proposed milestones.

## Released · [v0.2.0 · Offline & Self-Hosting](https://github.com/ale-saglia/life-platinum/releases/tag/v0.2.0)

| Area | What you can do today |
| --- | --- |
| Core MVP | Create collections and trophies, track progress, import and export JSON, and connect REST or MCP clients. |
| Self-hosting | Install a [prebuilt image](README.md#use-the-prebuilt-image) for AMD64 or ARM64 with Docker Compose and SQLite or PostgreSQL. |
| Offline access and sync | Enable a [local copy](docs/offline.md) on a trusted device, record changes while disconnected or waiting for the server, and resolve conflicts after reconnecting. |

## Implemented on main · v0.3.0 (unreleased) · English and Italian

- [x] Use the browser language on first visit, with English as the fallback. Keep Italian for existing accounts.
- [x] Add a language selector to the profile. Save the choice per account and use it offline.
- [x] Translate setup, sign-in, forms, errors, notifications and sync conflicts. Share translation files across Python, Jinja and JavaScript.
- [x] Format dates and numbers for the selected language. Preserve user content, stored dates, JSON formats, REST fields and MCP tool names.
- [x] Translate the remaining [project guides](README.md#documentation) into English.
- [x] Check for missing translations automatically and test both languages online and offline.

**[Browser acceptance test](scripts/check_offline.py)** Create a trophy in English, switch to Italian, reopen the app offline and record progress. After reconnecting, verify that the update appears exactly once, the original trophy title is unchanged and the selected language survives a new sign-in.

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
