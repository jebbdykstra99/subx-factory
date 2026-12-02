# Room spin-up: from a domain list to rooms (tooling for the ~150-domain rollout)

This is the tooling and the order of operations. It holds no domain names and changes no live thing. Real domain data arrives
in a separate data PR after the owner provides his list. Everything below runs on local files only.

## The three tools

| Tool | What it does | Writes |
| --- | --- | --- |
| `tools/spinup_ingest.py` | Reads the owner's list (CSV or JSON, `spinup/incoming.schema.json`), validates it, prints a normalized plan with batches | nothing, unless `--json OUT` (outside the repo or a real `spinup/out/`) |
| `tools/scaffold_room.py` | Builds a room checkout from a plan row and a local template room, then runs `stamp.py` logic and `room_static_check.py` on it | nothing by default; `--write --out DIR` keeps passing rooms |
| `tools/spinup_checklist.py` | Prints the per-room go-live checklist (AGENT and OWNER steps) | nothing |

All three are stdlib Python. None of them runs git, gh, DNS, Firebase, or a registrar. None adds anything to Featured Today.

## The incoming list

JSON shape: `spinup/incoming.schema.json`. A CSV with the same column names compiles to it (header row; an empty cell means the
key is absent; booleans are spelled `true` or `false`; the four theme colors are the columns `accentLight`, `accentDark`,
`accentFill`, `accentOn`).

- Every row: `domain` (plain lowercase ASCII) and `mode` (`room`, `doorway` or `parked`).
- `room` rows also need `name`, `tagline`, `theme` and an explicit `accountsOpen` (true or false, never defaulted).
  `room` and `siteId` default to the domain's first label (3 to 40 characters of a-z and 0-9); a hyphenated label needs them
  spelled out. Optional: `preview` (default true, noindex), `minAge` (18 or 21, default 18), `cluster`, `order`, `featCard`.
- `doorway` rows need a `topic` slug. `doorway` and `parked` rows go through `tools/spinup_render.py`'s own rules, so there is one
  rule set for them.
- Refused: duplicate domains, rooms or siteIds; a collision with `rooms.json`, `hub/src/rooms.json` or a legacy allowlist alias;
  the siteId `subx`; reserved and platform words; names or taglines with a dash, a private string or a control character;
  accent colors under WCAG AA 4.5:1 (accentLight on white, accentDark on black, accentOn on accentFill); a 64-hex string
  anywhere in the file; any domain on the off-repo `--exclusions FILE` (names held for legal review are never in the repo).

## Order of operations

1. Owner drops the list. An agent runs `python3 tools/spinup_ingest.py --from LIST --exclusions HELD.txt --json /tmp/plan.json --summary`.
2. Pick a clean live room as the template (a local checkout; it is read, never changed, never committed). Dry run a batch:
   `python3 tools/scaffold_room.py --plan /tmp/plan.json --template DIR --batch 1`. Fix the template or the list until it passes.
3. Print the checklist: `python3 tools/spinup_checklist.py --plan /tmp/plan.json --batch 1`.
4. Data PR (draft, both clearances needed): the plan's `roomsEntry` values appended to `rooms.json` with status `blocked`. Nothing is
   stamped or served from this PR. `ingest --write-rooms --owner-go REF` can append them locally; it refuses in CI and
   without an owner go, and it never edits an existing entry.
5. Owner gates, one batch at a time (suggested size 10): create the repos, push the scaffold output, GitHub Pages, DNS, Firebase
   authorized domains, seed `config/allowedSites/sites/<siteId>`, merge, flip `blocked` to `ready`, run the stamp workflow, hub
   listing, lift the preview. Agents prepare; the owner performs.

## Defaults a new room gets (rooms.json entry and site.json)

`status: blocked`, `preview: true` with `robots: noindex, nofollow`, `minAge: 18`, `stories.enabled: false`,
`redditCrosspost: false` (never loosened), `pixel: false`, explicit `accountsOpen`, `keepFiles: ["takedown.js"]`, theme tokens from
the list. The default theme is Light; no dark-default key is ever written. `CNAME` is exactly the apex domain. Light/Dark toggle,
x.com typography and WCAG 2.2 AA come from the pinned Shared Shell release that `stamp.py` writes.

## Template rule

This repo has no room markup template, so the scaffold reads one from a local checkout of a live room. Only these files are taken:
`index.html`, `styles.css`, the about, terms, privacy, guidelines, report and 404 pages, favicon, `takedown.js`,
`factory-signin.js`, `robots.txt`, `sitemap.xml`, `_redirects`. The template's name, domain and tagline are swapped for the new
room's, and any leftover of the template's own name, domain or siteId fails the room ("template residue"). The legal pages are
room copy: they need the privacy and legal reviewer's read before any go-live. Choose a template without topic-specific content.

## What stays out of this change

`factory/`, `tools/stamp.py`, `tools/spinup_render.py`, `build/rebuild.sh`, `rooms.json`, `hub/`, `topics/domains.json`, and the Featured
Today rotation. Any real domain, hub row or featured card belongs to the later data PR.
