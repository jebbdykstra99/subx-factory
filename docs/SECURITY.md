# Security rules

Threat model and decision rules for agents working in `subx-factory`. Prefer these rules over guessing, and over refusing routine work.

## Assets and trust boundaries

| Asset | Where it lives | Rule |
|---|---|---|
| Firebase project | `subx-skins` | One project for hub + rooms. Hosted web config: `https://subx-skins.web.app/firebase-web-config.json` (`FB_WEB_CONFIG_URL` in `factory/factory.js`). |
| Hub Hosting | site `subx-hub`, target `hub` | `hub/.firebaserc` maps `hub` → `subx-hub`. Never deploy the hub onto the `subx-skins` Hosting site (Master console). |
| Master console / hosted config | `subx-skins.web.app` | A Hosting deploy that drops `firebase-web-config.json` breaks room sign-in. |
| Room identity | `siteId` in room `site.json` / `rooms.json` | Writes are scoped by `siteId`. Proposed rules fail closed on Firestore `config/allowedSites` (`rules/ALLOWED_SITES.md`). Hub id `subx` is never on that allowlist. |
| Live Firestore / Storage rules | Firebase console | `rules/` holds proposed files and emulator tests. This repo never publishes rules. Diff the console copy before any publish. |
| Session | Firebase Auth on the page origin | `localStorage` is per origin. Shell pins do not move storage. |

Attackers of interest: cross-site auth loops, XSS via post Markdown or rail HTML, leaked keys or PII in a public repo, a Hosting or rules publish that locks every room out, and agents treating mocked tests as proof that live sign-in works.

## Auth and sign-in

Read `factory/factory.js` (`initFirebaseFromHostedConfig`) and `factory/factory-signin.js` before changing sign-in.

**Same-origin `authDomain`**

- When room or hub `site.json` has `"sameOriginAuth": true`, `factory/factory.js` sets `authDomain` to `location.hostname`. Hub and hub topic rooms set this (`hub/site/site.json`, `hub/site/t/jokes/site.json`).
- `canUseSameOriginRedirect()` is true only when `authDomain === location.hostname`.
- On mobile (iOS Safari, iOS Chrome, iOS Firefox, iPadOS desktop-mode Safari, Android) with same-origin auth, Google uses same-tab `signInWithRedirect`. Popup is not used.
- Desktop keeps popup-first. Cross-origin `authDomain` on mobile keeps popup-first and never redirects.
- Redirect is fail-closed: one attempt, then the recovery sheet and email fallback. No auto-redirect timer.
- Same-origin redirect also needs the Auth handler on that host (`https://<host>/__/auth/handler`) and the host on Firebase authorized domains. Do not turn on `sameOriginAuth` for a host that cannot serve `/__/auth/*`.
- Hub CSP must keep Google / Firebase Auth sources and `frame-src` `'self'` (`hub/firebase.json`, `hub/site/index.html`). `Cross-Origin-Opener-Policy` is `same-origin-allow-popups`. Guards: `python3 test/ios_google_signin.test.py`, `node test/same_origin_mobile_redirect.test.js`, `node test/ios_google_popup_gesture.test.js`.

**Never clear an auth change on mocked tests alone**

Unit tests that stub Firebase, abort Identity Toolkit, or run `vm` fakes (`test/accounts-gate.test.js`, `test/accounts-gate.headless.mjs`, most of `npm run check`) do not prove live sign-in. `tools/smoke.mjs` is read-only and blocks writes.

An auth or sign-in change is done only after an **unmocked live trace** on the real origin (production or a Hosting preview channel): open the join sheet, complete Google or email sign-in in a real browser, confirm the session survives reload, and record the URL, browser, viewport, and result. Cover iOS Safari and Chrome at a mobile viewport, plus desktop. See `.cursor/skills/verify/SKILL.md`.

Do not add auth bypasses, `"test:"` sessions, or a second sign-in path that skips Firebase.

## Secrets and PII

- Never commit secrets: service-account JSON, `ROOMS_TOKEN`, Admin SDK keys, private keys, `.env` with credentials, or a raw `AIza` web key in `factory/factory.js` (CI fails the `AIza` grep). Rooms load the hosted config instead.
- Never publish personal phone numbers, personal emails, or private / home addresses. `tools/room_static_check.py` hashes known private contacts and flags Denver address patterns.
- The only public contact phone is `+1-650-539-5005` (`brand/brand.json` `contactPhone`). Takedown email is `takedown@subx.it`.
- The Santa Monica mailing line already printed from `brand/brand.json` is the public SubX, LLC contact. Do not add other street addresses.
- Do not log tokens, cookies, or full Auth payloads into PRs, issues, or docs.
- Public copy checker also bans en/em dashes and the word `Grok` in room public files (`tools/room_static_check.py`).

## Routine vs high-stakes

**Routine (low risk).** Agents may prepare a PR. No production write.

- Docs, tests, comments, and CI that do not change runtime auth, CSP, or `siteId` routing.
- Hub copy or layout in `hub/src/` plus `python3 tools/brand_render.py`, with `--check` passing.
- Room `skin` / theme / tagline data that keeps identity locks in `docs/PRODUCT.md`.
- Proposed rules or emulator tests under `rules/` that are not published.
- Dry runs: `python3 tools/stamp.py --dry-run`, `python3 tools/dry_run.py`, `python3 tools/seed_allowed_sites.py` (default dry run), `python3 tools/drift_check.py`.
- Local and CI checks listed in `.cursor/skills/verify/SKILL.md`.

**High-stakes. Stop and get Jebb’s explicit approval before doing the live action.** A PR may propose the change. Agents do not perform the live step.

- Any auth / sign-in / `authDomain` / `sameOriginAuth` / Firebase authorized-domain / hosted `firebase-web-config.json` change that will reach users.
- Production or preview Hosting deploys: `firebase deploy --only hosting:hub --project subx-skins`, Hosting channels, or any deploy of the `subx-skins` site.
- Firestore or Storage rules publish, indexes publish, or `python3 tools/seed_allowed_sites.py --apply --project subx-skins`.
- Stamp workflow (`.github/workflows/stamp.yml`) with `dry_run=false`, room production deploys, DNS, or GitHub Pages changes.
- Lifting `preview` / noindex, flipping `accountsOpen`, kill switch, or adding a preview-locked room to the hub featured rail.
- Billing, paid services, or new third-party processors. This repo’s standing rule is no paid services (`README.md`).
- CSP relaxations (`unsafe-inline`, wildcards, dropping SRI), App Check changes, or Storage upload-rule changes.

If a task mixes routine and high-stakes work, land the routine PR and leave the live step for Jebb.

## Safe defaults

- Fail closed on allowlist, CSP, and redirect guards.
- Keep `factory/factory.js` at or under 255000 B (`tools/check_budget.sh`).
- Do not deploy rules from this repo. Do not force-push. Stamp never pushes room `main`.
- Do not point hub Hosting at the Master console site.
- When unsure whether a change is high-stakes, treat it as high-stakes and ask Jebb. Do not block a docs-only or test-only PR for that reason.
