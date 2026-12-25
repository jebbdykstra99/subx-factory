# Product

Canonical product rules for SubX. Agents follow these unless Jebb lifts a lock in writing.

## What SubX is

SubX is the `https://subx.it` hub plus Shared Shell niche community rooms on SubX domains. Brand line: `brand/brand.json` (`Small rooms for big interests.`). Operator: SubX, LLC. One SubX account works on the hub and in every room.

- Firebase project `subx-skins`. Hub Hosting site `subx-hub` (`hub/.firebaserc` target `hub`). Rooms stay self-contained GitHub Pages repos.
- Every room runs the same Shared Shell (`factory/`, current release `FACTORY_RELEASE.json` `v1.2.12`). Room differences are data in `site.json` (`siteId`, `features`, `skin`, `rail`, `nests`, `minAge`, `accountsOpen`, theme). Code differences need a row in `EXCEPTIONS.md`.
- Canonical room list: `rooms.json` (23 rooms, explicit boolean `accountsOpen`). Hub directory: `hub/src/rooms.json`. Public More rooms card: `factory/rooms-directory.json`.
- Hub topic rooms live on the hub domain with `siteId` `t-<slug>` (`hub/src/config.json` `topics.openSlugs`: books, pets, jokes, cute-animals, photography, gardening, dogs, camping, startups, board-games). Hub id `subx` holds accounts, never posts (`hub/site/site.json`).
- This repo stamps room repos by pull request (`tools/stamp.py`, `.github/workflows/stamp.yml`). Nightly drift is read-only (`tools/drift_check.py`).

## Who it serves

- Public readers: hub directory, highlights, topic rooms, and domain rooms. Anyone can read a live feed.
- Members: one Google or email account. Sign in on the hub or in a room, then post, reply, like, and report in rooms.
- Stewards and hybrid authors: labeled posts. Sample or steward copy stays labeled. Do not invent posts, times, or member counts.

## Core flows

### Hub directory

`https://subx.it` (`hub/site/index.html`) lists live rooms, featured rotation, highlights, and topic cards. Hub home takes no posts (`composePlaceholder`: `Posts live in the rooms. Post in a room.`). Highlights link back to the original post in its room. Render with `python3 tools/brand_render.py`. Do not hand-edit generated `hub/site/`.

### Shared Shell room reading, posting, and sign-in

A domain room or open topic room loads the Shared Shell. Guests can read. Sign in opens the join sheet (`factory/factory-signin.js`). A closed room is `accountsOpen: false` (or `accounts: "closed"`). `preview: true` is the preview banner only and never closes sign-ups. Empty copy uses the room `emptyState` / `skin.exploreEmpty`.

### Topic rooms

Open slugs render as real Shared Shell rooms at `https://subx.it/t/<slug>/` (example: `https://subx.it/t/jokes/`). Hidden, eligible, quiet, and archived topics stay `noindex,nofollow` until `active` (`hub/README.md`).

### Steward and hybrid posts

`factory/factory.js` `mapLive` sets `post.hybrid` when stored `steward` is `"hybrid"`, `hybrid` is `true`, or `whomark` reads Human + AI. `stewardPillHtml` then shows `Hybrid · Human + AI`. `steward: true` stays `AI steward · SubX`. WHOMARK labels stay exact: Human-made; AI steward · SubX; Human + AI.

Hybrid Path A stored shape, where applicable: `authorName: "Jebb Dykstra, Juno, Vesta and Iris"`, `steward: "hybrid"`, `whomark: "WHOMARK Human + AI"`, `hybrid: true`. Visible bylines may use `By Jebb Dykstra, Juno, Vesta and Iris` (`tools/byline_allow.py`). Operator, meta, and JSON-LD uses of that name fail.

### Cross-posting and share

The share sheet offers Copy link, Share to x.com, and Share to Reddit (`factory/factory.js`). `redditCrosspost` stays `false` on new rooms. Only `415chat` and `samochat` keep Reddit flags (`EXCEPTIONS.md` E16). Hub highlights are a read-only hand-off back to the source room, not a second feed of invented posts.

## Non-goals

- Shipping a Shared Shell change to a subset of rooms.
- Raising the `factory.js` cap to land a large view.
- Instant new rooms, new domains, or hub featured cards for held, paused, or preview-locked rooms.
- Lifting preview / noindex, flipping `accountsOpen`, or turning `features.videoPosts` on without Jebb.
- Invented posts, ranks, member counts, or live protection telemetry.
- Paid checkout. This repo's standing rule is no paid services (`README.md`).

## Hard standing locks

- **Shell uniformity.** Shared Shell changes ship to every room together, never to a subset. Stamp is one release (`tools/stamp.py`). A room-only code fork needs `EXCEPTIONS.md`.
- **`factory.js` core budget.** Keep `factory/factory.js` at or under 255000 B (`tools/check_budget.sh`). Current core is 254956 B. Big view-only features (profile, Chat, Nests, Notifications, and similar) ship as separate lazy-loaded files next to `factory.js` instead of raising the cap. Existing splits: `factory-signin.js`, `factory-video.js` (`features.videoPosts`, default off), `factory-gp.js`, `factory-rail.js`, `factory-reports.js`, `factory-featured.js`, `factory-hero.js`.
- Hybrid Path A badge fields stay as listed above when that post shape is used.
- Zero `"Grok"` in public UI labels (`tools/room_static_check.py`).
- Zero em dashes or en dashes in public copy.
- Never publish Jebb's personal cell number or Denver registered-agent address.
- Public phone is `+1-650-539-5005` only (`brand/brand.json` `contactPhone`). Public email is `takedown@subx.it`. Public mailing line already printed: `3019 Ocean Park Blvd, #193, Santa Monica, CA 90405`.
- `415chat` is San Francisco Bay Area. `samochat` is Santa Monica, not Samoa, American Samoa, or a Pacific-island room.
- Keep these identities exact in copy, topics, rails, and hub cards.

| Room | Identity | Grounding |
|---|---|---|
| `415chat` | San Francisco Bay Area | `415chat.com`, tagline `San Francisco, talking.`, topics `san-francisco` / `bay-area`, brief `NWS Bay Area` |
| `samochat` | Santa Monica | `samochat.com`, tagline `Santa Monica, talking.`, topics `santa-monica` / `los-angeles`, rail `productLocation` `LOX` |

- Other rooms keep the tagline and `siteId` already in `rooms.json` / `hub/src/rooms.json`. Do not reuse leftover 415/311 skin (`avatarInitials` `415`, `guest415`, `Talking about the city.`) on a room that is not `415chat`.
- Preview lock stays on `upsetchat`, `faachat`, and `praychat` until Jebb lifts it. Do not add those rooms to the hub featured rail.
- Held, paused, and preview-locked rooms stay out of `factory/rooms-directory.json`. Current `factory/rooms-directory.json` lists 14 live rooms and omits `boyfriendchat`, `upsetchat`, `faachat`, and `praychat`.
- New rooms default to `preview: true` and `robots: noindex, nofollow` (`spinup/ROOM_SPINUP.md`).
- Hub go-live indexing is `hub/src/config.json` `topics.hubNoindex` (`false`). Do not flip it, empty the sitemap, or change `hub/site/robots.txt` without Jebb.
- Lifted rooms: `tools/room_static_check.py` with `expect_indexable` allows noindex only on room `404.html` and `report.html` (templates: `factory/404.html`, `hub/site/report.html`). Preview-banner copy on a lifted room starts with `Beta:`.
- Ship what a real visitor can use on a phone today. Prefer a working feed, sign-in, and room identity over a new surface.

## Where to look

| Need | File |
|---|---|
| Brand, phone, mailing line | `brand/brand.json` |
| Release bytes and opt-in load rules | `FACTORY_RELEASE.json` |
| Room stamp data | `rooms.json` |
| Declared room differences | `EXCEPTIONS.md` |
| Hub render | `hub/README.md`, `python3 tools/brand_render.py` |
| Shared shell pin rules | `shell/README.md` |
| Design / UX | `docs/DESIGN.md` |
| Security and approval split | `docs/SECURITY.md` |
| End-to-end verification | `.cursor/skills/verify/SKILL.md` |
