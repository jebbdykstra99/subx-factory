# Design and UX

How SubX should look and behave. Match the Shared Shell and hub that already ship. Do not invent a second visual system.

## Aesthetic

Modern, clean, authentic niche community. Light is the default everywhere. Dark is a toggle, not the default.

- Shared chrome lives in `factory/styles.css` (stamped to rooms as `factory-shell.css` by `tools/stamp.py`) plus always-on `factory/factory-md.js`, `factory/factory-more.js`, and `factory/factory-discover.js`. Rooms add identity through `site.json` `skin` and `theme` (`accentLight`, `accentDark`, `accentFill`, `accentOn` in `rooms.json`).
- Hub copy, logo, and contact lines come from `brand/brand.json`. Render with `python3 tools/brand_render.py`. Do not hardcode brand strings in `hub/src/` templates. Hub CSS source is `hub/src/templates/hub.css` (generated `hub/site/hub.css`).
- Theme: hub `hub/site/theme.js` and shell `factory/factory-md.js`. `localStorage` key `subx_theme` (legacy `subx-hub-theme`). No stored value means light. The control does not follow `prefers-color-scheme`.
- Type is the system sans stack. Hub `--ui` / `--display`: `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif` (`hub/site/styles.css`). `hub/src/templates/hub.css` states no bundled font files. Hosting CSP `font-src 'self'` (`hub/firebase.json`).
- WHOMARK labels stay policy: Human-made; AI steward · SubX; Human + AI. Art may change; labels may not (`assets/whomark/`, hub `hub/src/whomark/`).

## Locked visual standards

- Light Mode default. Locked light canvas for new work is `#F7F8FA`. Hub Arena empty cells and pill hover already use `#F7F8FA` (`hub/site/hub.css`).
- Deep Navy Dark Mode canvas is `#0C1A33`. Arena owl fill and placement cards already use `#0C1A33` (`hub/site/index.html`, `hub/site/hub.css`). Dark Mode uses zero pure `#000000` as the canvas. `node test/hub_header_auth_pill.test.mjs` already fails hub header chrome that paints pure `#000000`.
- Shipped Shared Shell tokens today (`factory/styles.css`): light `--bg: #ffffff`; dark `--bg: #000000`, `--surface: #0f0f12`, `--text: #e7e9ea`. Hub room tokens (`hub/site/styles.css`) match that pair. New Dark Mode work follows Deep Navy `#0C1A33` and does not introduce pure `#000000`.
- WCAG 2.2 AA, including 320px Reflow (SC 1.4.10) and `>=44px` touch targets on coarse pointers.
- Zero `"Grok"` in public UI labels. Zero em dashes or en dashes in UI copy.
- Shell uniformity: Shared Shell chrome ships to every room together. Do not restyle one room's chrome unless `EXCEPTIONS.md` declares it (example: upsetchat fork files listed in that room's `rooms.json` `keepFiles`, `EXCEPTIONS.md` E25).

## Shared Shell tokens (`factory/styles.css`)

Light (`html[data-subx-shell]`):

| Token | Hex |
|---|---|
| `--bg` / `--surface` / `--card` / `--nav-bg` | `#ffffff` |
| `--nav-text` / `--text` / `--text-strong` | `#0f1419` |
| `--text-muted` / `--text-light` | `#536471` |
| `--border` | `#eff3f4` |
| `--accent-on` | `#111111` |

Dark (`html[data-subx-shell][data-theme="dark"]`):

| Token | Hex |
|---|---|
| `--bg` / `--nav-bg` | `#000000` |
| `--surface` / `--card` | `#0f0f12` |
| `--nav-text` / `--text` | `#e7e9ea` |
| `--text-muted` / `--text-light` | `#8b98a5` |
| `--border` | `#2f3336` |

Room accent ink and fill come from `rooms.json` and must stay WCAG AA 4.5:1 (`python3 test/accent_contrast.test.py`).

## Hub tokens (`hub/site/styles.css`, `hub/site/hub.css`)

Light: `--bg` `#ffffff`, `--text` `#0f1419`, `--text-muted` `#536471`, `--accent` `#1d9bf0`, `--border` `#eff3f4`. Dark hub tokens today: `--bg` `#000000`, `--surface` `#0f0f12`, `--text` `#e7e9ea`. Hub home theme attribute is `data-hub-theme`. Arena placements: navy `#0C1A33`, light cell `#F7F8FA`, ink `#0B1526`. Arena pill `min-height: 44px`.

## Typography

- Root stays `100%`. Floor `13px` (`--font-size-label: 0.8125rem`).
- Scale in `factory/styles.css`: `--font-size-body` `1rem` / `--line-height-body` `1.5`, `--font-size-nav` `1.1875rem`, `--font-size-name` `1rem`, `--font-size-meta` `0.875rem`, `--font-size-control` `0.9375rem`, `--font-size-rail-title` `1.25rem`.
- Hub uses the same rem tokens in `hub/site/hub.css`.

## Layout

- Shared Shell body `max-width: 1280px`. Desktop left rail `240px` (`factory/styles.css`).
- Hub: `--nav-w: 275px`, `--right-w: 330px` (`hub/site/styles.css`). Three columns: left nav, center feed, right rail.
- No clipped left rail and no overlapping columns.
- Skip link, `main#main`, landmarks, named inputs, and photo `alt` come from `factory/factory-md.js`.
- Preview, kill, and listen bars must not cover the left-nav logo (`--subx-top-chrome-h`).
- Hub home (`hub/site/index.html`) and open topic rooms (`hub/site/t/jokes/index.html`) load the shell. Other hub pages stay static.

## Mobile first

Most sign-in and reading happens on a phone. Verify at `390x844` and `320x568`, then desktop `1280x800` or `1440x900`.

- Touch targets: 24px minimum, 44px on coarse pointers (`test/wcag_aa.test.py`, `factory/styles.css`).
- No horizontal overflow at 320px (WCAG 2.2 SC 1.4.10). No clipped left rail and no overlapping columns. Hub header Sign in / Join and the signed-in account pill stay usable at 390px and 320px (`test/hub_header_auth_pill.test.mjs`).
- Target iOS Safari and Chrome (including iOS Chrome `CriOS`).

## Honesty of the UI

- Do not present mocked, placeholder, or fixture UI as a live product. Headless fixtures (`test/fixtures/`) stay in tests.
- Empty feed uses `emptyState`. Empty Explore uses `skin.exploreEmpty`. Profile empty uses `skin.profileEmpty`. Loading copy may say the feed is loading. It may not invent posts.
- Preview rooms keep the preview banner and noindex. Do not restyle a preview room to look launched.
- Guest, signed-out, unverified-email, and closed-room (`accountsOpen: false`) states must match `factory/factory.js`. `preview: true` does not hide Register or Google.
- If Firebase fails to start, Join / Like / Reply say sign-in is unavailable. Do not fake a signed-in session.
- Hub Arena placements stay labeled. Do not invent live puzzle counts, ranks, or solve times (`test/hub_arena_placement.test.py`).
- After a hub source change, re-render and keep `hub/site/` matching `python3 tools/brand_render.py --check`.

## Accessibility baseline

Meet WCAG 2.2 AA on Shared Shell and hub: contrast 4.5:1 text, focus ring, skip link, landmarks, named inputs, `alt` on meaningful images. Checks: `python3 test/wcag_aa.test.py`, `node test/wcag_dom.test.mjs`, `python3 test/accent_contrast.test.py`, `node test/hub_header_auth_pill.test.mjs`.

## Verify

Any UI, layout, copy, or chrome change follows `.cursor/skills/verify/SKILL.md`: real repo checks, then a real browser at desktop and mobile viewports, including Light, Dark, and 320px reflow.
