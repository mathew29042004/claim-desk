# Database schema

PostgreSQL 17, SQLAlchemy 2 models in `backend/claimdesk/db/models.py`, changes only through Alembic in
`backend/migrations`.

## Tables

| Table | What it holds | Important rules |
|---|---|---|
| departments | departments and their monthly budget | unique name; CHECK budget > 0 |
| employees | people, their role and manager | unique email; CHECK role |
| users | login accounts, failed logins, lock time | one per employee, unique email |
| claims | the claims | CHECK title length, status, total >= 0; `version` for optimistic locking |
| expense_lines | lines of a claim | CHECK category, description length, amount > 0; deleted with the claim |
| receipts | one uploaded file per line | UNIQUE (employee, SHA-256); CHECK file type and size |
| budgets | used money per department and month | UNIQUE (department, year, month); CHECK 0 <= used <= amount |
| payments | one payment per claim | UNIQUE claim; unique idempotency key per person; append only |
| notifications | in-app notifications | partial index on unread rows |
| notification_outbox | notifications waiting to be sent | partial index on NEW rows |
| claim_history | every step of a claim: who, what, note, when | append only (trigger); indexes on claim_id and actor_id |

## Decisions

**Money: `numeric(12,2)`.** Exact to the paisa, up to ₹9,999,999,999.99. Float can give rounding errors in sums.
In Python it is always `Decimal`, and the API sends it as a string.

**Keys: identity or UUIDv7?** We use `bigint` identity. There is one database, ids are 8 bytes instead of 16, and new
rows go to the end of the index. UUIDv7 is better when ids are made in several places or must not be guessed. Our
ids can be guessed, so every endpoint checks who is asking and gives 404 for claims you can't see.

**Status, role, category: CHECK on text.** They are fixed because the code depends on them. We did not use ENUM:
adding a value is easy but removing one is not.

**Times: `timestamptz`.** It stores one exact moment whatever the server's time zone. The date of an expense is
`date` because it has no time.

**Duplicate receipts: UNIQUE.** The service checks first to give a clear message, but two uploads at the same
moment can both pass that check. `uq_receipts_file` on `(employee_id, sha256)` lets only one in.

**Foreign keys** are not indexed automatically, so each one has an index. A test checks this.

**N+1 queries.** Relationships are `lazy="raise"`, so a forgotten load is an error, and `selectinload` is written
where it is needed. A page of claims is always 3 queries (claims, lines, receipts); a test counts them.

**Budget rows are made when first needed.** The first approval of a month inserts the row from the department's
monthly budget with `ON CONFLICT DO NOTHING`, so two approvals at once can't make two rows.

**Claim history: its own table, append only.** Each step of a claim (created, submitted, approved, returned, rejected,
paid) adds one row in the same transaction as the change, so a rolled back step leaves no history. The
same `refuse_change()` trigger as on payments stops UPDATE and DELETE, even for the table owner.

**Title search: pg_trgm.** `ILIKE '%mumbai%'` cannot use a normal B-tree index because the text can be anywhere in
the title. `ix_claims_title_trgm` is a GIN index on the title's trigrams (three-letter pieces). In `PERF.md` a rare
word goes from 26.953 ms to 1.143 ms. A word that is in most titles is still slow, because almost every row matches.
`%` and `_` typed by the user are escaped, so they are searched as plain characters.

## Row-level security

The API already checks who can see a claim. Row-level security is a second check inside PostgreSQL, so a forgotten
check in the code still cannot show someone else's claim.

- At the start of each transaction the API runs `set_config('app.user_id', <id>, true)`. `true` means only for this
  transaction, so a connection from the pool never keeps the last person's id.
- `app_user_id()` reads it. With no id set, no claims are visible at all.
- **claims**: you can read and change a claim if it is yours, one of your team's (you are their manager), or you
  are finance. You can only insert a claim for yourself.
- **expense_lines** and **receipts** follow their claim: a line is visible only if its claim is.
- `claim_owner` owns the tables and is not limited, so migrations, the seed and `perf.py` see everything. The
  outbox worker does not read claims, so it needs no user.

A test checks that Divya's claim is seen by Divya, Arjun and Lakshmi but not by Karthik or Meena, that Karthik's
UPDATE changes no rows and that he cannot insert a claim for Divya.

## Approving a claim

One transaction, in `ClaimService.approve`:

1. read the claim and check who is approving
2. if it is the manager and the total is above ₹25,000, it becomes MANAGER_APPROVED and nothing else changes
3. otherwise lock the budget row of this month (`SELECT ... FOR UPDATE`)
4. check the budget and add the total to `used`
5. update the claim with `WHERE version = <the version we read>`; if no row changes, someone else changed it: 409
6. add the outbox rows

If any step fails, nothing is saved. Two approvals that need the same budget wait for each other at step 3, so
the second one sees what the first one used.

## Paying a claim

The payment row and the PAID status are saved in one transaction. `payments.claim_id` is unique, so a claim can be
paid once even if two people click at the same time. With an `Idempotency-Key`, the same request again gives back
the first answer instead of an error.

## Notifications

The outbox row is saved in the same transaction as the change, so a rolled back change never sends anything.
After the response a background task runs the worker, and a thread checks every 3 seconds for rows left behind.
The worker takes one row with `FOR UPDATE SKIP LOCKED`, sends the email, inserts into `notifications` and marks the
row SENT. A trigger on `notifications` calls `pg_notify`, and the API listens and pushes it to the open SSE streams.
If the server stops between the email and the commit, the email can be sent twice.

## Roles

| Role | Used by | Rights |
|---|---|---|
| claim_owner | Alembic, tests | owns the tables |
| claim_api | the API | SELECT, INSERT, UPDATE. DELETE only on expense_lines and receipts. No DDL, cannot change payments |

`claim_api` has statement_timeout 4s, lock_timeout 3s and idle_in_transaction_session_timeout 20s. The lock timeout
is shorter than the statement timeout, so waiting for a lock gives its own error (503 TRY_AGAIN).

Passwords are Argon2 hashes. Database passwords and the JWT secret come from `.env`, never from the code.

## Changes

| Migration | Change |
|---|---|
| 0001 | All tables, constraints, triggers and roles (Day 3) |
| 0002 | Composite and partial indexes, measured in `PERF.md` (Day 3) |
| 0003 | `claim_history` table, append only |
| 0004 | `pg_trgm` and the GIN index for title search |
| 0005 | Row-level security on claims, expense_lines and receipts |

A change after a migration has run is a new numbered file, never an edit of an old one.
