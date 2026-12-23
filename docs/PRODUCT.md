# Product principles

Canonical product rules for SubX. Agents follow these unless Jebb lifts a lock in writing.

## What SubX is

SubX is a multi-tenant shell for small, single-topic rooms. Brand line: `brand/brand.json` (`Small rooms for big interests.`). Hub: `https://subx.it` (Firebase project `subx-skins`, Hosting site `subx-hub`). One SubX account works on the hub and in every room.

- Every room runs the same Shared Shell (`factory/`, current release in `FACTORY_RELEASE.json`). Room differences are data in the room `site.json` (`siteId`, `features`, `skin`, `rail`, `nests`, `minAge`, `accountsOpen`, theme). Hub copies live at `hub/site/site.json` and `hub/site/t/<slug>/site.json`. Code differences need a row in `EXCEPTIONS.md`.
- Canonical room list: `rooms.json` (`siteId`, domain, `accountsOpen`, stamp order). Hub directory: `hub/src/rooms.json`. Public “More rooms” card: `factory/rooms-directory.json`.
- Hub topic rooms live on the hub domain with `siteId` `t-<slug>` (`hub/src/config.json` `topics.openSlugs`). The hub id `subx` holds accounts, never posts.
- This repo stamps room repos by pull request (`tools/stamp.py`, `.github/workflows/stamp.yml`). Rooms stay self-contained. Nightly drift is read-only (`tools/drift_check.py`).

## Visitors and customers first

Ship what a real visitor can use on a phone today. Prefer a working feed, sign-in, and room identity over a new surface.

- Do not add features, rooms, or hub cards that no live visitor asked for.
- Do not list held, paused, or preview-locked rooms on the hub featured rail or in `factory/rooms-directory.json`.
- `preview: true` is the preview banner only. It never closes sign-ups. A room is closed only when `accountsOpen` is `false` (or `accounts` is `"closed"`). Every `rooms.json` row must carry an explicit boolean `accountsOpen`.
- Empty, error, and signed-out states must be honest. Sample or steward copy is labeled. Do not invent posts, times, or member counts.

## Room identity locks

Keep these identities exact in copy, topics, rails, and hub cards.

| Room | Identity | Grounding |
|---|---|---|
| `415chat` | San Francisco Bay Area | `415chat.com`, tagline `San Francisco, talking.`, topics `san-francisco` / `bay-area`, brief `NWS Bay Area` |
| `samochat` | Santa Monica | `samochat.com`, tagline `Santa Monica, talking.`, topics `santa-monica` / `los-angeles`, rail `productLocation` `LOX` |

`samochat` is Santa Monica. Do not describe it as Samoa, American Samoa, or a Pacific-island room.

Other rooms keep the tagline and `siteId` already in `rooms.json` / `hub/src/rooms.json`. Do not reuse 415/311 leftover skin (`avatarInitials` `415`, `guest415`, “Talking about the city.”) on a room that is not 415chat.

## Preview and noindex locks

Leave preview and noindex in place unless Jebb explicitly lifts them.

- New rooms default to `preview: true` and `robots: noindex, nofollow` (`spinup/ROOM_SPINUP.md`).
- Today `rooms.json` keeps that lock on `upsetchat`, `faachat`, and `praychat`. Their notes say not to add them to the hub featured rail.
- Hub topic pages stay `noindex,nofollow` until the topic is `active` (`hub/README.md`). Hidden, eligible, quiet, and archived topics stay hidden from search.
- Hub go-live indexing is `hub/src/config.json` `topics.hubNoindex` (`false` since 2026-11-04). Do not flip it, empty the sitemap, or change `hub/site/robots.txt` without Jebb.
- Lifted rooms: `tools/room_static_check.py` with `expect_indexable` allows noindex only on room `404.html` and `report.html` (templates: `factory/404.html`, `hub/site/report.html`). Preview-banner copy on a lifted room starts with `Beta:`.
- `factory/rooms-directory.json` omits preview-locked rooms.

## Where to look

| Need | File |
|---|---|
| Release bytes and opt-in load rules | `FACTORY_RELEASE.json` |
| Room stamp data | `rooms.json` |
| Declared room differences | `EXCEPTIONS.md` |
| Hub render | `hub/README.md`, `python3 tools/brand_render.py` |
| Shared shell pin rules | `shell/README.md` |
| Design / UX | `docs/DESIGN.md` |
| Security and approval split | `docs/SECURITY.md` |
| End-to-end verification | `.cursor/skills/verify/SKILL.md` |
