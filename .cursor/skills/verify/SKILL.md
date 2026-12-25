---
name: verify
description: Verify a subx-factory change end-to-end with real repo checks, live HTTP smoke, desktop and mobile browser passes, and an unmocked live auth trace when sign-in changed. Use before marking work done or opening a PR.
---

# Verify (subx-factory)

Do not mark work complete until the checks below that apply to the change have been run and the evidence is reported. Read `docs/PRODUCT.md`, `docs/DESIGN.md`, and `docs/SECURITY.md` first.

Work from the repo root. Commands and paths below exist in this repository.

## 1. Know what changed

| Kind | Examples | Extra proof |
|---|---|---|
| Docs / tests only | `docs/`, `test/`, comments, this skill | Repo checks in section 2 |
| Public UI or copy | `hub/src/`, `brand/brand.json`, room copy | Re-render, live HTTP, browser |
| Shared Shell / `factory.js` | `factory/`, `shell/` | Budget, rebuild, browser on hub and a room |
| Auth / sign-in | `factory/factory-signin.js`, `sameOriginAuth`, hub CSP, `authDomain`, App Check | Unmocked live trace. High-stakes (`docs/SECURITY.md`) |
| Rules / infra / deploys | `rules/`, `hub/firebase.json`, seed `--apply`, Hosting | High-stakes: Jebb approves merge and the live step |

## 2. Local static and unit checks

Install once if needed: `npm ci --no-audit --no-fund`. Require 100% pass.

```
npm run check
node --check factory/factory-signin.js
npx eslint --no-eslintrc -c .eslintrc.json factory/factory.js factory/factory-signin.js factory/factory-gp.js factory/factory-rail.js factory/factory-reports.js factory/factory-hero.js factory/factory-featured.js factory/factory-more.js factory/factory-md.js factory/factory-video.js
! grep -n 'AIza' factory/factory.js factory/factory-signin.js factory/factory-gp.js factory/factory-rail.js factory/factory-reports.js factory/factory-featured.js factory/factory-hero.js factory/factory-md.js factory/factory-more.js factory/factory-video.js
build/rebuild.sh --check
python3 tools/brand_render.py --check
tools/check_budget.sh
python3 -c "import json; json.load(open('rooms.json'))"
node test/wcag_dom.test.mjs
node test/hub_header_auth_pill.test.mjs
```

`npm run check` does not run those three CI gates from `.github/workflows/ci.yml`: `node --check factory/factory-signin.js`, the exact `npx eslint --no-eslintrc -c .eslintrc.json ...` command above, and the exact `! grep -n 'AIza' ...` check above.

Then run every standalone `test/*.py` file, plus the remaining CI jobs in `.github/workflows/ci.yml` that `npm run check` does not already cover:

```
python3 test/ci_pinning.test.py
python3 test/room_static_check.test.py
python3 test/shell_pin.test.py
python3 build/whomark.py --check --no-png && node test/whomark.test.js
python3 test/hub_brand.test.py && python3 test/hub_social.test.py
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
python3 test/accent_contrast.test.py
bash test/rebuild-check.test.sh
```

`test/hub_featured_rotation.test.py` needs `tzdata`. `test/hub_storage_guard.py` is a helper module imported by `test/stories_module.test.py` and `test/hub_social.test.py`, not a standalone test. Also run leftover standalone `test/*.py` files: `python3 test/botclass.test.py`, `python3 test/explore_layout.test.py`, `python3 test/hub_hero.test.py`, `python3 test/hub_logo.test.py`, `python3 test/hub_rooms_preview.test.py`, `python3 test/hub_search_overlay.test.py`, `python3 test/hub_wave2_layout.test.py`, `python3 test/partner_hold.test.py`, `python3 test/partner_room_display_name.test.py`, `python3 test/partner_rooms.test.py`. If rules files changed: `cd rules/tests && npm ci --no-audit --no-fund`, then the exact `rules/tests/package.json` scripts `npm run test:allowlist`, `npm run test:allowlist:hub`, `npm run test:step1`, `npm run test:step3`, `npm run test:storage`, `npm run test:storage:baseline`, `npm run test:hub`, `npm run test:hub:dm-on`, `npm run test:hub:main`, `npm run test:topics`, `npm run test:topics:baseline`, `npm run test:video`, and `npm run test:video:shipped`. CI `rules-hub` runs that set except `test:step3` and `test:storage:baseline`.

Hub source edits: `python3 tools/brand_render.py` then `--check`. Do not hand-edit generated `hub/site/`.

If a check fails, fix it. Do not skip a failing gate because a narrower test passed. A docs-only change still needs this section. It does not need a live auth trace.

## 3. Live unmocked HTTP smoke

Hit the real origins. Do not mock. Record status, key headers, and a body scan. Header checks use includes, not a brittle exact match of the full header block.

| Request | Expect |
|---|---|
| `GET https://subx.it/` | 200 HTML. Title includes `SubX`. Headers include `x-content-type-options: nosniff`, `referrer-policy: strict-origin-when-cross-origin`, and a CSP that includes Firebase Auth sources from `hub/firebase.json`. |
| `GET https://subx.it/t/jokes/` | 200 HTML for an `openSlugs` topic room. |
| `GET https://subx-skins.web.app/firebase-web-config.json` | 200 JSON. Body has `projectId` `subx-skins`. Do not print secret values. |

Body and header scan:

- No service-account JSON, raw `AIza` in factory scripts, or hosted-config secrets in the PR.
- Public phone is `+1-650-539-5005` only. No personal cell. No Denver registered-agent street address.
- Public UI labels: zero `"Grok"`. Zero em dashes or en dashes.

Never prescribe mutating live `POST`s without an explicit flag-off guard. This skill's live HTTP checks are read-only `GET`s.

## 4. Live unmocked browser trace

Required for any UI, layout, copy, chrome, auth, or sign-in change. A UI-only change needs the browser pass in this section (navigation, Light/Dark, 320px). It does not need a completed Google or email sign-in unless sign-in itself changed. Auth or sign-in changes require an unmocked live browser trace, including completed sign-in. Mocked or aborted tests (`test/accounts-gate.test.js`, `test/accounts-gate.headless.mjs`, `vm` fakes, `tools/smoke.mjs`) do not clear the auth trace.

1. When fixing an auth bug: reproduce the failure on the live deployed origin before the fix, and include pre-fix live failure notes in the PR report.
2. Real browser navigation. Zero console errors and zero page errors.
3. Signed-out load. Join / Sign in opens the real sheet.
4. Auth or sign-in changes only: complete Google or email sign-in in the browser (no stubbed `firebase.auth()`). UI-only changes skip this step and the signed-in checks in step 5.
5. Auth or sign-in changes only: confirm the signed-in header / account pill, then reload and confirm the session holds.
6. Light and Dark via the header toggle (`subx_theme`). Light is the default.
7. 320px reflow (`320x568`): no horizontal overflow, `>=44px` targets on coarse pointers, header pill not colliding.
8. Desktop about `1280x800` or `1440x900` and mobile `390x844`. On mobile, check iOS Safari and Chrome when the change touches layout, tap targets, or sign-in.
9. Hub: `sameOriginAuth` is true, so mobile Google must use same-tab redirect on `subx.it`, and `authDomain` must equal the page host.
10. After the fix, repeat the exact flow on the live deployed origin.
11. Record URL, browser, viewport, and outcome. If you cannot sign in, say so and do not claim auth is verified.

Do not deploy Hosting, change authorized domains, or publish rules to make the trace possible unless Jebb approved that live step.

UI-only changes still need the browser pass (navigation, Light/Dark, 320px). They do not need a completed Google or email sign-in unless sign-in itself changed. Auth or sign-in changes still need the unmocked live browser trace, including completed sign-in.

Surfaces: hub `hub/site/` after render (sign-in needs `https://subx.it` or an approved preview), topic room `https://subx.it/t/jokes/`, domain room from `rooms.json` (example `https://415chat.com`, `https://samochat.com`). `415chat` is San Francisco Bay Area. `samochat` is Santa Monica.

## 5. Edge cases

- Signed out, signed in, reload, and back navigation.
- Empty feed / empty Explore (`emptyState`, `skin.exploreEmpty`).
- Preview banner still present on `upsetchat`, `faachat`, `praychat`. noindex unchanged unless Jebb lifted it.
- `accountsOpen: false` still closes Register / Google. `preview: true` does not.
- Firebase init failure copy, popup blocked, in-app browser note, unverified email on write.
- Room `404.html` and `report.html` stay noindex on lifted rooms.
- Light and Dark if tokens or chrome changed.
- Shared Shell change still uniform: do not verify a subset of rooms as if the shell shipped to one room only.

## 6. Required verification report

Put this on the PR (body or comment) before calling work done:

- Full commit SHA (40 hex).
- Commands run and pass/fail (or CI link), including `npm run check`, `node --check factory/factory-signin.js`, the CI `npx eslint --no-eslintrc -c .eslintrc.json ...` command, the CI `! grep -n 'AIza' ...` check, `build/rebuild.sh --check`, `python3 tools/brand_render.py --check`, `tools/check_budget.sh`, standalone `test/*.py` files, and `node test/wcag_dom.test.mjs`.
- Live HTTP evidence: each URL, status code, and header/body scan result.
- Live browser evidence when section 4 applies: URL, browser, viewport, Light/Dark, 320px, console/page errors. Include sign-in outcome only when auth or sign-in changed.
- For auth bugfixes: the unmocked live-trace notes from section 4, including the pre-fix live failure.
- PII / secret hygiene result.
- Residual risks and anything you could not verify, and why.

## Done means

- Section 2 checks passed at 100%.
- Applicable live HTTP smoke done.
- Applicable browser passes done, including Light, Dark, and 320px when UI changed.
- Auth changes have an unmocked live trace. If the trace is blocked, the PR says so and auth is not verified or cleared.
- Preview / noindex / WHOMARK / contact locks still hold.
- Shared Shell uniformity and the `factory.js` budget still hold.
- The verification report is on the PR.
