# Room allowlist: config/allowedSites

Status: proposed, NOT published. Nothing in this repo publishes rules or writes to Firestore.

## What changed

The proposed rules no longer carry a hardcoded room list.

- `rules/firestore.rules.proposed`, `rules/firestore.rules.hub-signin.proposed` and its `.dm-on` twin:
  `factorySite(data)` is `allowedSiteId(data.siteId)`, which is true only when
  `config/allowedSites/sites/{siteId}` exists and has `allowed == true` (the boolean, not the string).
- `rules/storage.rules.proposed`: `factorySiteId(siteId)` reads the same doc through `firestore.get()` and also
  requires `canonical == siteId`, so the short Firestore aliases stay denied for uploads, as before.
  `uploadsAllowed()` (the uploads-off list) is unchanged.
- `match /config/allowedSites` and `match /config/allowedSites/sites/{siteId}`: `allow read, write: if false`.
  No client can read, create, update or delete the allowlist, a signed-in admin session included.
  Only the Admin SDK (which bypasses rules) writes it.
- Fail closed: a missing doc, a missing `allowed` field, or `allowed != true` denies. There is no default-open path.
- The hub id `subx` is never in the allowlist. The hub sign-in files keep `hubSite()` (`siteId == 'subx'`) for accounts.

## Read budget

Firestore rules allow at most 10 `exists()` / `get()` / `getAfter()` document reads on a single-document request and
20 on a batch or transaction. Reads of the same path in one evaluation are cached and count once. The allowlist adds
one document (`config/allowedSites/sites/{siteId}`) per evaluation. The heaviest current paths (post plus rateLimits
batch, hide plus report batch, DM message create) use about 3 to 5 other documents, so they stay well under the cap.
Storage adds one cross-service Firestore read per upload or delete check.

## Seed set (26 docs)

22 canonical room siteIds from `rooms.json` (ready, blocked and preview rooms alike):
`311chat`, `atmchat`, `behindtheblackwall`, `cobra`, `boyfriend`, `buffet`, `gaichat`, `cia`, `booze`, `27chat`,
`bartchat`, `buffettchat`, `recruitchat`, `808chat`, `415chat`, `samochat`, `airlineschat`, `amachat`, `popechat`,
`gpchat`, `upsetchat`, `faachat`.

4 aliases that live posts carry: `airlines` (canonical `airlineschat`), `ama` (`amachat`), `atm` (`atmchat`),
`btbw` (`behindtheblackwall`).

Doc shape:

    canonical: { siteId, allowed: true, canonical: <siteId>, room: <rooms.json room>, source: "rooms.json", updatedAt }
    alias:     { siteId, allowed: true, canonical: <target>, aliasOf: <target>, source: "alias", updatedAt }
    parent config/allowedSites: { kind: "allowedSites", version: 1, siteIdCount: 26, sourceSha, updatedAt }

## Owner order (do not reorder)

1. Merge this PR only after Aegis Key 1, Juno Key 2 and the owner's merge go.
2. Dry run and review the exact docs:

       python3 tools/seed_allowed_sites.py

3. Owner only, Admin SDK service account file in `GOOGLE_APPLICATION_CREDENTIALS`, no emulator variable set:

       python3 tools/seed_allowed_sites.py --apply --project subx-skins

   It first scans the distinct `siteId` values on live `posts` and stops if any is not in the plan. It writes only
   docs that are missing or differ, never deletes, and a second run writes nothing.
4. In the Firebase console (project `subx-skins`), confirm `config/allowedSites/sites` holds the 26 docs.
5. Diff the console's live Firestore rules against `rules/firestore.rules.proposed` (the console copy may differ),
   then publish Firestore rules. If this runs before step 3, every room is denied.
6. Publish Storage rules from `rules/storage.rules.proposed`. The console asks to let Storage rules read Firestore
   (cross-service rules); accept it, or every upload is denied.
7. Smoke: a post, a profile save and a photo upload in one room that has uploads on.

Rollback: re-publish the previous console rules. The allowlist docs can stay; nothing else reads them.

## Adding a room later

Add the room to `rooms.json`, then run the seed (dry run, then the owner `--apply`). No rules publish is needed.

## Tests

    cd rules/tests && npm install --no-audit --no-fund
    npm run test:allowlist          # proposed file
    npm run test:allowlist:hub      # hub sign-in file
    npm run test:step1 && npm run test:hub:main && npm run test:hub && npm run test:hub:dm-on
    npm run test:storage            # Storage + Firestore emulators (cross-service read)
    python3 test/seed_allowed_sites.test.py
