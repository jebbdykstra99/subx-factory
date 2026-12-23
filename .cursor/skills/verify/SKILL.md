---
name: verify
description: Verify a subx-factory change end-to-end with real repo checks, desktop and mobile browser passes, an unmocked live auth trace when sign-in changed, edge cases, and concrete PR evidence. Use before marking work complete or opening or updating a PR.
---

# Verify (subx-factory)

Do not mark work complete until the checks below that apply to the change have been run and the evidence is on the PR. Read `docs/PRODUCT.md`, `docs/DESIGN.md`, and `docs/SECURITY.md` first.

Work from the repo root. Commands and paths below exist in this repository.

## 1. Know what changed

Classify the diff:

| Kind | Examples | Extra proof |
|---|---|---|
| Docs / tests only | `docs/`, `test/`, comments | Repo checks in §2 |
| Hub UI or copy | `hub/src/`, `brand/brand.json` | Re-render + browser on hub |
| Shell / room chrome | `factory/`, `shell/` | Budget, rebuild, browser |
| Auth / sign-in | `factory/factory-signin.js`, `sameOriginAuth`, hub CSP, `authDomain` | Unmocked live trace (§4) |
| Rules / allowlist / Hosting | `rules/`, `hub/firebase.json`, seed `--apply` | High-stakes: Jebb approves the live step (`docs/SECURITY.md`) |

## 2. Run real repo checks

Install once if needed: `npm ci --no-audit --no-fund`.

Always run the local bundle and the syntax / budget gates CI uses:

```
npm run check
node --check factory/factory-signin.js
npx eslint --no-eslintrc -c .eslintrc.json factory/factory.js factory/factory-signin.js factory/factory-gp.js factory/factory-rail.js factory/factory-reports.js factory/factory-hero.js factory/factory-featured.js factory/factory-more.js factory/factory-md.js factory/factory-video.js
tools/check_budget.sh
! grep -n 'AIza' factory/factory.js factory/factory-signin.js factory/factory-gp.js factory/factory-rail.js factory/factory-reports.js factory/factory-featured.js factory/factory-hero.js factory/factory-md.js factory/factory-more.js factory/factory-video.js
build/rebuild.sh --check
python3 -c "import json; json.load(open('rooms.json'))"
```

Then run the CI jobs that match the diff (full list: `.github/workflows/ci.yml`):

```
python3 test/ci_pinning.test.py
python3 test/room_static_check.test.py
python3 test/shell_pin.test.py
python3 build/whomark.py --check --no-png && node test/whomark.test.js
python3 tools/brand_render.py --check && python3 test/hub_brand.test.py && python3 test/hub_social.test.py
python3 test/hub_cat_rotation.test.py
python3 test/hub_arena_placement.test.py
python3 test/hub_featured_rotation.test.py
python3 test/stories_module.test.py
python3 test/whomark_hub.test.py
python3 test/byline_allow.test.py
python3 tools/topics_seed.py --check && python3 tools/topic_domains.py --check && python3 test/topics.test.py
python3 test/spinup_ingest.test.py && python3 test/scaffold_room.test.py
python3 tools/spinup_render.py --check && python3 test/spinup.test.py
python3 test/seed_allowed_sites.test.py && python3 tools/seed_allowed_sites.py --dry-run > /dev/null
python3 test/wcag_aa.test.py
node test/wcag_dom.test.mjs
node test/hub_header_auth_pill.test.mjs
```

`test/hub_featured_rotation.test.py` needs `tzdata`. If rules files changed:

```
cd rules/tests && npm ci --no-audit --no-fund
npm run test:hub && npm run test:allowlist && npm run test:step1 && npm run test:storage
```

Hub source edits: `python3 tools/brand_render.py` then `python3 tools/brand_render.py --check`. Do not hand-edit generated `hub/site/` and skip the render.

If a check fails, fix it. Do not skip a failing gate because a narrower test passed.

## 3. Browser: desktop and mobile

UI, layout, copy, hub, shell chrome, or routing changes need a real browser. Headless unit tests are not enough.

1. Serve or open the surface the change affects.
   - Hub: `hub/site/` after render. Static pages can be opened from that folder. Sign-in needs a Hosting origin (`https://subx.it` or a hub preview channel).
   - Topic room: `https://subx.it/t/<slug>/` for an `openSlugs` room (for example `jokes`).
   - Domain room: the live room host from `rooms.json` (for example `https://415chat.com`, `https://samochat.com`) or a stamped local folder via `node tools/smoke.mjs` (read-only; not a substitute for a live UI pass).
2. Exercise the flow a visitor uses: load, navigate, open the relevant control, submit or cancel, reload.
3. Repeat at **desktop** (about 1280×800 or 1440×900) and **mobile** (`390x844`, and `320x568` if header or nav changed).
4. On mobile, check iOS Safari and Chrome when the change touches layout, tap targets, or sign-in.
5. Check every other page that shares the state, data, or chrome you touched (hub home `hub/site/index.html`, `hub/site/rooms.html`, the topic page, the room feed).
6. Hunt regressions on surrounding flows. Confirm behavior, not a single screenshot.

Identity locks while browsing: `415chat` is San Francisco Bay Area; `samochat` is Santa Monica.

## 4. Auth / sign-in: unmocked live trace

Required for any change to Google or email sign-in, join / register, `authDomain`, `sameOriginAuth`, hub Auth CSP, `factory/factory-signin.js`, or session restore.

Mocked or aborted tests (`test/accounts-gate.test.js`, `test/accounts-gate.headless.mjs`, vm fakes, `tools/smoke.mjs`) do **not** clear this step.

Live trace, unmocked, on the real origin:

1. Signed-out load. Join / Sign in opens the real sheet.
2. Complete Google or email sign-in in the browser (no stubbed `firebase.auth()`).
3. Confirm the signed-in header / account pill, then reload and confirm the session holds.
4. Mobile viewport: iOS Safari and Chrome. Desktop: popup path.
5. Hub: `sameOriginAuth` is true, so mobile Google must use same-tab redirect on `subx.it`, and `authDomain` must equal the page host.
6. Record URL, browser, viewport, and outcome. If you cannot sign in (no credentials, no preview deploy), say so on the PR and do not claim auth is verified.

Do not deploy Hosting or change authorized domains to make the trace possible unless Jebb approved that live step.

## 5. Edge cases

Cover the states the change can break:

- Signed out, signed in, reload, and back navigation.
- Empty feed / empty Explore (`emptyState`, `skin.exploreEmpty`).
- Preview banner still present on preview-locked rooms (`upsetchat`, `faachat`, `praychat`); noindex unchanged unless Jebb lifted it.
- `accountsOpen: false` still closes Register / Google; `preview: true` does not.
- Firebase init failure copy, popup blocked, in-app browser note, unverified email on write.
- Room `404.html` and `report.html` stay noindex on lifted rooms (`factory/404.html`, `hub/site/report.html`).
- Light and Dark if tokens or chrome changed.
- Narrow width: no overflow, 44px targets, header pill not colliding.

## 6. Evidence on the PR

Put concrete evidence in the PR body or a PR comment:

- Commands run and pass/fail (or CI link).
- URLs opened, viewports, browsers.
- What you clicked and what happened.
- For auth: the unmocked live-trace notes from §4.
- Screenshots or a short recording of the desktop and mobile passes when UI changed.
- Anything you could not verify, and why.

A docs-only change still needs §2. It does not need a live auth trace.

## Done means

- Applicable §2 checks passed.
- Applicable browser passes done on desktop and mobile.
- Auth changes have an unmocked live trace, or the PR states the trace is blocked.
- Preview / noindex / identity locks still hold.
- Evidence is on the PR.
