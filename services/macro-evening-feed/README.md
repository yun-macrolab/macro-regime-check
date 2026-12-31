# Evening public feed

The local v2 implementation and owner-only correction preparation are specified in [CONTRACT-V2.md](CONTRACT-V2.md). Bot v2 adoption is a separate sender rollout. The transfer description below remains the supported v1 contract. Synthetic examples are in `fixtures.mjs`; never ingest them into the live service.

This isolated Cloudflare Pages service accepts only reviewed public exports. GitHub Pages reads `/v1/public/latest` without credentials; the Bot has no repository or deployment access. Existing publishing jobs and schedules are unchanged.

Only `public/` is the Pages asset root. `_worker.js` bundles `worker.mjs` and `feed.mjs`. Tests, configuration, `.wrangler/`, environment files and private material are never static assets. The only configured key is the owner's Ed25519 **public** key. D1 binding `FEED_DB` points to the dedicated `macro-evening-feed` database. No additional account, paid service or administrator token is required by the Bot.

## Transfer contract

POST `/v1/validate` (no persistence) or `/v1/ingest` with exactly `Content-Type: application/json`, no content encoding, and at most 32768 UTF-8 bytes. `X-Feed-Timestamp` is the current UTC Unix second. `X-Feed-Signature` is the standard Base64 encoding of the 64-byte Ed25519 signature. Sign these UTF-8 bytes, then concatenate the exact request body bytes:

```
macro-evening-feed:v1\nPOST\n<request path>\n<timestamp>\n
```

The timestamp tolerance is 300 seconds. The path is part of the signature. Never transmit the private key. The owner manages the key in the Bot's approved secret store.

The input has exactly `schema_version` (number 1), `cutoff_kst` (valid date, 16:30:00+09:00), `x`, and `foreign_press`. Each source has only `status` and `items`; statuses are `ok`, `partial`, `failed`. Limits are 3 X posts and 1 press article. An item has exactly the nine fields defined in `feed.mjs`. Publication times fall strictly after the previous daily cutoff and at or before this cutoff. Evidence requires a non-root official HTTPS URL; query parameters, fragments, redirects and credentials are rejected. The allowlists are technical publication boundaries, not endorsements. Upstream per-item editorial review must confirm the actual source and evidence; URL shape checks cannot establish the truth of a claim or that a remote page remains available.

Malformed envelopes return 422 without storage. A malformed source cannot discard the other source. Rejected items are omitted and counted; status becomes `partial`, never normal zero. Unknown fields in items are rejected. There is no raw body, rejected-item, header or signature logging in the application.

On first authenticated ingest the service creates the table described by `schema.sql`. A unique cutoff prevents replacement: identical validated contents are idempotent; changed contents return 409. Older arrivals remain historical and do not replace the latest cutoff. Failure records preserve previous `ok` editions independently per source. GET supplies both latest and last-good records with their original dates. Before the first ingest, an uninitialized database returns 503; the site retains its approved static baseline and explicitly reports failed retrieval. After initialization, an empty database returns 404.

## Private validation diagnostics

Only an authenticated v2 validation that produces a valid envelope queues a private diagnostic. The existing D1 binding stores a single bounded row per validation. There is no HTTP reader. An operator with existing access to the dedicated D1 console can use this read-only query.

```sql
SELECT minute_kst, x_input, x_passed, x_rejected, x_1, x_2, x_3,
       press_input, press_passed, press_rejected, press_1
FROM v2_validation_recent ORDER BY minute_kst DESC LIMIT 10
```

Time comes from D1 at minute precision. Each source counts submitted candidates. Item slots are one-based and contain a fixed stage and reason for the first failed check, or null. For a source or aggregate failure, the first slot holds the source-wide reason, and passed and rejected are null because no item checks ran. A malformed source also has unknown input size. The public rejection sentinel stays at one. Sender-reported collection failure with a valid empty list has zero receiver rejections.

The view expires entries after 24 hours. Each successful private write removes expired rows and limits the table to the newest 64 in the same D1 batch. Physical cleanup waits for the next authenticated v2 validation during inactivity. [D1 backup retention](https://developers.cloudflare.com/d1/reference/time-travel/) is independent. No per-request identifier, user data, payload, URL, authentication data, exception or arbitrary text is stored. Public reads and ingestion never invoke this collector.

Collection uses the request execution context in the background. Missing diagnostics can mean a failed or interrupted write. Always compare the existing authenticated response and keep the sender's zero-rejection gate. Diagnostics do not prove ingestion, delivery, or the cause of an earlier run. To roll back, restore the previous correction-aware release. Leave editions and the correction ledger untouched.

## Checks and deployment

Run `node --test services/macro-evening-feed/feed.test.mjs` (Node with `node:sqlite`) and the repository's full `python -X utf8 scripts/run_checks.py`. Tests generate only ephemeral signing keys and synthetic cases in memory. They are not production seeds.

Use the existing Wrangler OAuth session from this directory: `wrangler pages deploy public --project-name macro-evening-feed --branch main`. Do not print account metadata, read unrelated projects, or upload any directory other than `public`. The owner already created the dedicated D1 database; bindings are supplied by `wrangler.toml`. Validate with the owner's approved real export before ingest. The first approved cutoff, 2026-12-27, remains the v1 baseline with unknown review counts.

The static baseline in `site/evening_desk.js` contains only that reviewed export: X `ok` zero, press `partial` zero. It remains visible if the service is missing or damaged. The browser polls the single public URL once a minute while the X or press view is open, with a 10-second timeout; the new reader explicitly requests `?history=1` with a 256 KiB read limit while queryless GET stays within 64 KiB. It uses text nodes and HTTPS links, keeps earlier examples and navigation, and labels overdue data after the following cutoff. Receipt more than one hour after cutoff is labelled delayed (excluding the first manual trial).

Rollback the site with a normal `git revert` and the normal checks and main-only push hook. Keep the database to preserve publication dates. To close receiving, deploy the same service without `FEED_PUBLIC_KEY`; authenticated POST then fails closed with 503. Never rewrite published history or replace the owner's approved first file with test fixtures.
