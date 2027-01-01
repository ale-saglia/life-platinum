# Life Platinum roadmap

The next priority is to make the entire app usable in English and Italian, including offline. Life Platinum will remain self-hosted first, with one application container, a REST API and optional MCP access.

Version numbers below are proposed milestones. Check [GitHub Releases](https://github.com/ale-saglia/life-platinum/releases) for published versions.

## Available on main

| Milestone | What you can do today |
| --- | --- |
| v0.1.0 · Core MVP | Run Life Platinum with Docker Compose and SQLite or PostgreSQL. Create collections and trophies, track progress, import and export JSON, and connect REST or MCP clients. |
| v0.2.0 · Offline access and sync | Enable a [local copy](docs/offline.md) on a trusted device, record changes while disconnected or waiting for the server, and resolve conflicts after reconnecting. |

## Next · v0.3.0 · English and Italian

- [ ] Use the browser language on first visit, with English as the fallback. Keep Italian for existing accounts.
- [ ] Add a language selector to the profile. Save the choice per account and use it offline.
- [ ] Translate setup, sign-in, forms, errors, notifications and sync conflicts. Share translation files across Python, Jinja and JavaScript.
- [ ] Format dates and numbers for the selected language. Preserve user content, stored dates, JSON formats, REST fields and MCP tool names.
- [ ] Translate the remaining [project guides](README.md#documentation) into English and start a changelog.
- [ ] Check for missing translations automatically and test both languages online and offline.

**Acceptance test.** Create a trophy in English, switch to Italian, reopen the app offline and record progress. After reconnecting, verify that the update appears exactly once, the original trophy title is unchanged and the selected language survives a new sign-in.

## Then · v0.4.0 · Mobile experience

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
