# Database checkpoint · 2026-12-13

The GrowthPilot X dashboard showed only `leads` in the public table list.
Its Definition view showed a UUID primary key named `lead_id` with
`gen_random_uuid()`, nullable text origin and source, nullable real visits,
and nullable double precision website time and views per visit. All three
named non-negative checks existed. Only views had an upper bound excluding
infinity and NaN. No remote writes were made.

## Hosted migration 001 · 2026-12-13

Applied `20261213000100_reconcile_leads.sql` in the GrowthPilot X SQL Editor
after approval. The manual run did not record a CLI migration version.
Reconcile migration history before using a CLI push on this project.

The catalog confirmed the UUID primary key is now `lead_uuid` with
`gen_random_uuid()`. All five features remain nullable with their original
types and no defaults. Five numeric checks enforce finite non-negative
values. The lead count remained zero. RLS is enabled without policies.
Effective table privileges were empty for anon, authenticated and service_role.

## Hosted migration 002 · 2026-12-13

Applied [business_profiles](migrations/20261213105211_business_profiles.sql)
via Supabase MCP. Renamed the local file from version `20261213000200` to
match the recorded version `20261213105211`. Only 002 appears in hosted
history. The manual 001 still needs reconciliation before a CLI push.

Verified all 11 columns, the UUID primary key, defaults, checks and trigger.
A rolled-back test confirmed UUID generation, INR and timestamp defaults,
rejection of NULL and space-only names and lowercase currency, and automatic
updated_at replacement with created_at preserved. Both tables had zero rows
afterwards. RLS is on with no profile policies. anon, authenticated and
service_role had no table privileges or direct trigger function execution rights.

## Hosted migrations 003–011 · 2026-12-14

Applied in order through MCP on GrowthPilot X. Verified local [migration](migrations)
filenames match hosted history for 002–011 and the SQL stayed unchanged.
Reconcile the manual 001 history before using a CLI push.

Hosted verification found 13 primary keys, 30 validated foreign keys and
one RLS read policy per table. No anonymous table access or authenticated
client writes were granted. Both SQL suites passed with rollback on the
empty project. Extra checks rejected incomplete consent, a second SENDING
row for one lead and SENT without provider evidence. All 13 counts stayed zero.

Supabase advisors reported no health findings. Review EXECUTE for anon and
authenticated on the pre-existing public.rls_auto_enable() event trigger
function attached to ensure_rls. The application trigger functions are
restricted. Three composite FKs lack full covering indexes on interactions,
followups and campaign_events. Reassess the 15 unused indexes after workloads
exist. No advisor remediation or seed inserts were applied.

| Step | Scope |
|---|---|
| 003 | Products with generated margins and estimated or actual cost basis |
| 004 | Leads with one optional course interest, consent and CRM status |
| 005–006 | Interaction timeline and prediction history |
| 007 | Campaigns and allocations with lead-specific prediction references |
| 008 | Content calendar, persistent follow-ups and approval invalidation |
| 009 | Campaign event attribution, origins and deduplication |
| 010 | Knowledge documents and append-only application audit records |
| 011 | Auth membership, read policies and explicit backend privileges |

004 requires empty leads. For populated environments, prepare a reviewed
backfill before enforcing ownership. Run each migration transactionally.
011 introduces authenticated reads for active members, with documents and
audit logs restricted to owners. Members can read their own active memberships.
The service role bypasses RLS. The future API must enforce workspace and
role checks, including active owner approval, on all writes. Delivery still
requires consent, recipient, cooldown, atomic claiming and provider checks.
No scheduler or sending code is included.

Run [schema.sql](tests/schema.sql) and [workspaces.sql](tests/workspaces.sql)
after 011 on an empty disposable Supabase database only. The second test
uses a temporary Auth user inside a rolled-back transaction. Local verification
used PGlite with simulated Auth roles and auth.uid(), without any live users.

## Replay checklist for other environments

1. Run the two statements in [inspect.sql](inspect.sql) separately in the
   hosted SQL Editor. Review grants, policies, existing constraints and
   invalid row counts. Stop for unexpected objects or invalid rows.
2. Confirm consumers can switch from `lead_id` to `lead_uuid`. Check with
   Ankush about seconds and fractional visits/time before narrowing any type.
3. Review hosted changes before applying. Tables start with RLS and closed
   API access. Migration 011 adds scoped reads and backend privileges.
4. Apply pending [migrations](migrations) in filename order through a
   Supabase migration runner, once per version. For a disposable Supabase
   database using SQL Editor, run each file in its own transaction.
   The profile migration deliberately fails if the table already exists.
   Manual SQL Editor runs do not record migration versions.
5. Repeat inspection. Expect unchanged lead count, zero invalid rows,
   the renamed UUID key, five numeric checks, and an empty business_profiles
   table on first setup. Seed data belongs to a later step.

## Local verification

Run [tests/schema.sql](tests/schema.sql) as owner on a disposable migrated
database. It rolls back its fixtures. Tested with temporary PGlite and
stand-in Supabase roles on a fresh database and a replica of the observed
DDL. Additional checks covered conflict rollback, preservation of UUIDs
and fractions, repeat reconciliation, and missing UUID default repair.
