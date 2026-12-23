# Design and UX principles

How SubX should look and behave. Match the Shared Shell and hub that already ship. Do not invent a second visual system.

## Aesthetic

Modern, clean, authentic niche community. Light is the default everywhere. Dark (“Lights Out”) is a toggle, not the default.

- Shared chrome lives in `factory/styles.css` (stamped to rooms as `factory-shell.css` by `tools/stamp.py`) plus always-on `factory/factory-md.js`, `factory/factory-more.js`, and `factory/factory-discover.js`. Rooms add identity through room `site.json` `skin` and `theme` (`accentLight`, `accentDark`, `accentFill`, `accentOn` in `rooms.json`).
- Hub copy, logo, and contact lines come from `brand/brand.json`. Render with `python3 tools/brand_render.py`. Do not hardcode brand strings in `hub/src/` templates.
- Room pages should feel like that room (tagline, rail, nests), inside the same three-column shell: left nav, center feed, right rail.
- Keep WHOMARK disclosure labels as policy: Human-made; AI steward · SubX; Human + AI. Art may change; labels may not (`README.md`, `assets/whomark/`).

## Mobile first

Most sign-in and reading happens on a phone. Design and verify at phone width first, then desktop.

- Target iOS Safari and Chrome (including iOS Chrome `CriOS`). Also check a narrow phone width.
- Existing browser tests use `390x844` and `320x568` (`test/hub_header_auth_pill.test.mjs`) and `390x844` with `1200x800` / `1440x900` (`test/wcag_dom.test.mjs`). Use those viewports unless the change needs another size.
- Touch targets: 24px minimum, 44px on coarse pointers (`test/wcag_aa.test.py`, Wave 3). Type floor 13px (`0.8125rem`).
- No horizontal overflow, no clipped left rail, no overlapping columns. Preview, kill, and listen bars must not cover the left-nav logo (`--subx-top-chrome-h`).
- Hub header Sign in / Join and the signed-in account pill must stay usable at 390px and 320px.

## Visual consistency

Shared shell chrome stays consistent across the hub, topic rooms such as `https://subx.it/t/jokes/`, and stamped domain rooms.

- Same nav, compose, feed, rail, legal footer, skip link, and Light/Dark tokens.
- Room accent is ink and fill from `rooms.json`, at WCAG AA 4.5:1. Do not restyle one room’s chrome unless `EXCEPTIONS.md` declares it (example: upsetchat fork files listed in that room’s `rooms.json` `keepFiles`, EXCEPTIONS.md E25).
- Hub static pages use the strict CSP and hub CSS (`hub/site/hub.css`). Hub home (`hub/site/index.html`) and open topic rooms (`hub/site/t/jokes/index.html`) load the shell and Firebase Auth.
- After a hub source change, re-render and keep `hub/site/` matching `python3 tools/brand_render.py --check`.

## Honesty of the UI

Show only what is real.

- Do not present mocked, placeholder, or fixture UI as a live product. Headless fixtures (`test/fixtures/`) stay in tests.
- Do not ship dummy rails, fake “live” counts, sample session times, or invented highlight rows (`test/hub_arena_placement.test.py` already bans sample times or rows on The Arena hub placements).
- Empty states use the room’s `emptyState` / `skin.exploreEmpty` copy. Loading copy may say the feed is loading. It may not invent posts.
- Preview rooms keep the preview banner and noindex. Do not restyle a preview room to look launched.
- Guest, signed-out, unverified-email, and closed-room (`accountsOpen: false`) states must match the real gate in `factory/factory.js`. `preview: true` does not hide Register or Google.
- If Firebase fails to start, Join / Like / Reply say sign-in is unavailable. Do not fake a signed-in session.

## Accessibility baseline

Meet WCAG 2.2 AA on Shared Shell and hub: contrast, focus ring, skip link, landmarks, named inputs, `alt` on meaningful images. Checks: `python3 test/wcag_aa.test.py`, `node test/wcag_dom.test.mjs`, `python3 test/accent_contrast.test.py`.

## Verify

Any UI, layout, copy, or chrome change follows `.cursor/skills/verify/SKILL.md`: real repo checks, then a real browser at desktop and mobile viewports, including the edge states the change touches.
