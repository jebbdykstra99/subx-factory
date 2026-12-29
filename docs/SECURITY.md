# Security rules

Threat model and decision rules for agents working in `subx-factory`. Prefer these rules over guessing.

## Assets and trust boundaries

| Asset | Where it lives | Rule |
|---|---|---|
| Firebase project | `subx-skins` | One project for hub + rooms. Hosted web config: `https://subx-skins.web.app/firebase-web-config.json` (`FB_WEB_CONFIG_URL` in `factory/factory.js`). |
| Hub Hosting | site `subx-hub`, target `hub` | `hub/.firebaserc` maps `hub` to `subx-hub`. Never deploy the hub onto the `subx-skins` Hosting site. |
| Master console / hosted config | `subx-skins.web.app` | A Hosting deploy that drops `firebase-web-config.json` breaks room sign-in. |
| Room identity | `siteId` in room `site.json` / `rooms.json` | Writes are scoped by `siteId`. Proposed rules fail closed on Firestore `config/allowedSites` (`rules/ALLOWED_SITES.md`). Hub id `subx` is never on that allowlist. |
| Live Firestore / Storage rules | Firebase console | `rules/` holds proposed files and emulator tests. This repo never publishes rules. Diff the console copy before any publish. |
| Session | Firebase Auth on the page origin | `localStorage` is per origin. Shell pins do not move storage. |

Attackers of interest: cross-site auth loops, XSS via post Markdown or rail HTML, leaked keys or PII in a public repo, a Hosting or rules publish that locks every room out, and agents treating mocked tests as proof that live sign-in works.

## Auth and sign-in

Read `factory/factory.js` (`initFirebaseFromHostedConfig`) and `factory/factory-signin.js` before changing sign-in.

- When room or hub `site.json` has `"sameOriginAuth": true`, `factory/factory.js` sets `authDomain` to `location.hostname`. Hub and hub topic rooms set this (`hub/site/site.json`, `hub/site/t/jokes/site.json`).
- `canUseSameOriginRedirect()` is true only when `authDomain === location.hostname`.
- On mobile with same-origin auth, Google uses same-tab `signInWithRedirect`. Desktop keeps popup-first. Cross-origin `authDomain` on mobile keeps popup-first.
- Redirect is fail-closed: one attempt, then the recovery sheet and email fallback. No auto-redirect timer.
- Same-origin redirect also needs the Auth handler on that host and the host on Firebase authorized domains. Do not turn on `sameOriginAuth` for a host that cannot serve `/__/auth/*`.
- Hub CSP must keep Google / Firebase Auth sources and `frame-src` `'self'` (`hub/firebase.json`, `hub/site/index.html`). `Cross-Origin-Opener-Policy` is `same-origin-allow-popups`. App Check reCAPTCHA is active on `subx.it`. Guards: `python3 test/ios_google_signin.test.py`, `node test/same_origin_mobile_redirect.test.js`, `node test/ios_google_popup_gesture.test.js`.

**Standing verification rule:** No auth or sign-in PR clears on mocked unit tests alone. It requires a real, unmocked live browser trace.

Unit tests that stub Firebase, abort Identity Toolkit, or run `vm` fakes (`test/accounts-gate.test.js`, `test/accounts-gate.headless.mjs`, most of `npm run check`) do not prove live sign-in. `tools/smoke.mjs` is read-only and blocks writes.

An auth or sign-in change is done only after an unmocked live trace on the real origin: reproduce the failure on the live deployed origin before the fix when this is a bugfix, then verify the same flow on that origin after. Complete real Google or email sign-in (no stubbed `firebase.auth()`), confirm the session survives reload, and record URL, browser, viewport, and result. See `.cursor/skills/verify/SKILL.md`.

Do not add auth bypasses, test sessions on production, or a second sign-in path that skips Firebase.

## Secrets and env names (names only)

Never commit values. Names that appear in this repo:

| Name | Where |
|---|---|
| `ROOMS_TOKEN` | `.github/workflows/stamp.yml` (stamp PRs only) |
| `CORE_BUDGET_BYTES` | optional override for `tools/check_budget.sh` |
| `CHROME` | headless tests (`test/wcag_dom.test.mjs`, `tools/smoke.mjs`) |

Rooms load the hosted web config. CI fails a raw `AIza` grep on factory scripts. Never commit service-account JSON, Admin SDK keys, private keys, or `.env` with credentials.

## Deploy safety

**Critical lock:** NEVER deploy `subx-skins` room hosting from `hosting-live` alone. On Nov 11, 2026 a `hosting-live`-only deploy of `index.html` deleted `https://subx-skins.web.app/firebase-web-config.json` and broke sign-in on every room.

Safe hub-only production command (Jebb still approves the live step):

```
cd hub && firebase deploy --only hosting:hub --project subx-skins --non-interactive
```

The hub-only hub/firebase.json runs its privacy predeploy hook, which runs
scripts/predeploy-privacy-check. After production deployment, run python3 scripts/postdeploy-privacy-check
from the repository root and require a match with the latest legal approval. See hub/README.md for staged copies.

Preview channel (also owner-approved): `cd hub && firebase hosting:channel:deploy golive --only hub --expires 7d --project subx-skins` (`hub/README.md`). Never point hub Hosting at the Master console site. Never deploy rules from this repo. `factory/firestore.indexes.json` is not the project's full index set.

## Decoy and defense privacy

Never publish literal decoy locations, names, routes, collection paths, registry filenames, strings, or thresholds in docs or public repos. Describe by category only.

Xythra is detection, attribution, and evidence handoff only. No hack-back. No offensive countermeasures. This repo has no Xythra runtime. Do not invent one.

Zero legacy defense names in these files.

## Data-privacy locks

- No PII or secrets in logs, PRs, issues, or docs. Do not log tokens, cookies, or full Auth payloads.
- No personal gmail addresses. No `Co-authored-by:` trailers. `test/spinup.test.py` rejects a personal gmail fixture.
- Never publish personal phone numbers, personal emails, or private / home addresses. Never publish Jebb's personal cell number or Denver registered-agent address. `tools/room_static_check.py` flags Denver address patterns and hashes known private contacts.
- Public phone is `+1-650-539-5005` only. Public email is `takedown@subx.it`. Partner-room render tests ban extra contact strings (`test/partner_room_display_name.test.py`).
- The Santa Monica mailing line already printed from `brand/brand.json` is the public SubX, LLC contact. Do not add other street addresses.
- Public copy checker bans en/em dashes and the word Grok in room public files (`tools/room_static_check.py`).

## Governance

A runtime PR needs Aegis (K1) + Juno (K2) + Quinn (QA) + green CI (`.github/workflows/ci.yml`).

**Ships-off PRs.** Docs, tests, and code that keep every security, enforcement, video, and feature control strictly `off`, do not publish rules, and do not flip flags. Video stays off: `features.videoPosts` default off, proposed `videoRoom()` empty (`test/video-posts.test.js`, `npm run test:video:shipped`).

**Owner-only high-stakes.** Jebb's explicit approval is required before merge or the live step. His 4 major areas:

1. Direction and taste (`docs/PRODUCT.md`, `docs/DESIGN.md`).
2. Money and irreversible actions.
3. External voice.
4. High-stakes deploys and infra.

That owner-only set explicitly covers auth / sign-in / `authDomain` / App Check / CSP, billing / Stripe, Firestore / Storage rules publishes, indexes publish, IAM / secrets / service accounts, moving any security / Xythra / video (`videoRoom()` / `features.videoPosts`) flag out of `off` (to `shadow` or `on`), `allowedSites` (`python3 tools/seed_allowed_sites.py --apply --project subx-skins`), new rooms / domains, DNS, and production deploys.

Also owner-only: stamp with `dry_run=false`, lifting preview / noindex, flipping `accountsOpen`, kill switch, adding a preview-locked room to the hub featured rail, Hosting preview channels, CSP relaxations, and Storage upload-rule changes.

Auth / sign-in changes never clear on mocked unit tests alone. They require an unmocked live browser trace.

If a task mixes routine and high-stakes work, land the routine PR and leave the live step for Jebb.

## Safe defaults

- Fail closed on allowlist, CSP, and redirect guards.
- Keep `factory/factory.js` at or under 255000 B (`tools/check_budget.sh`).
- Do not publish rules from this repo. Do not force-push. Stamp never pushes room `main`.
- Keep video and other default-off features off unless Jebb moves the flag.
- When unsure whether a change is high-stakes, treat it as high-stakes and ask Jebb. Do not block a docs-only or test-only PR for that reason.
