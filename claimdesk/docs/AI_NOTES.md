# AI usage log

Capstones 1 to 4 were built by our team. We used an AI coding assistant (Claude Code) partially, mainly for some of
the tougher parts where we got stuck, and to check our work against the workshop plan. The normal screens, routes,
rules and most tests were written by us. We reused the layout and the plain style of our earlier LeaveDesk capstone,
which was built on the same stack.

## Our requirements and decisions

These were decided by us. For a few of them we asked the assistant for options and then picked one.

- Follow the workshop plan only, and keep the code simple
- Four categories with their own limits: travel ₹30,000, hotel ₹8,000, meals ₹1,500 (receipt above ₹500), office
  ₹5,000; expenses at most 60 days old; at most 20 lines
- The budget is used when the claim is finally approved, so two approvals cannot spend the same money
- Finance cannot approve or pay their own claim
- Account locked for 15 minutes after five wrong passwords
- Own demo people and department budgets
- Check the whole project against the plan

## Where the assistant helped

We only went to the assistant for the tough tasks:

1. Locking the budget row so two approvals at the same moment cannot overspend (`SELECT ... FOR UPDATE`, and
   `populate_existing` so the locked row is read again).
2. Paying a claim only once, with the unique `payments.claim_id` and the `Idempotency-Key`.
3. The outbox worker and the live notifications with PostgreSQL LISTEN/NOTIFY and server-sent events.
4. Reading the query plans in `PERF.md`, and the partial indexes and keyset paging.
5. The receipt upload progress bar and the Vitest tests that wait for Material dialogs to close.
6. Checking the whole project against the workshop PDF at the end.
7. Row-level security: how to tell PostgreSQL who is asking with a pooled connection (`set_config` with `true` in
   each transaction), and fixing the database tests that broke once it was on.

## Main prompts (shortened)

1. Two finance people can approve claims at the same moment and the budget goes below zero. How do we stop this?
2. How do we make sure a double click on Pay does not pay twice?
3. How do we send notifications after the claim is saved, without losing them if the server stops?
4. The manager's queue still reads 2,075 buffers with the new index. Explain this query plan.
5. How do we show upload progress in Angular, and why does our test not see the request after the dialog?
6. Read and check everything against the PDF and the rules, and tell us what is missing.
7. How do we add row-level security when every request uses the same database user from a pool?

## What was asked and produced

| Step | Ours | Help from the assistant |
|---|---|---|
| Day 1 | `SPEC.md`, `claimdesk/domain/`, `demo.py`, unit tests | reviewed the rules |
| Day 2 | `API_SPEC.md`, `claimdesk/api/`, API tests, Dockerfile and Compose file | idempotent pay |
| Day 3 | `SCHEMA.md`, `claimdesk/db/`, migrations, `perf.py` | budget lock, outbox worker, query plans in `PERF.md` |
| Day 4 | `UI_SPEC.md`, `frontend/`, Vitest and Playwright tests | upload progress, live notifications, dialog test fixes |
| Extras | claim history, title search, row-level security, PWA, `race.py` | row-level security and the test changes for it, reading the trigram plans |

## Issues found and fixed

1. **Creating a claim gave a 422.** New lines had no id but the domain needed one. Fixed in the route and the service.
2. **A foreign key had no index.** `payments.paid_by` only had a partial index. Found by the test that checks every
   foreign key. A plain index was added.
3. **The manager's queue was still slow.** One partial index on status still read 2,075 buffers. Found by reading
   the plan. Split into two partial indexes, now 248 buffers.
4. **We checked that the budget test really tests the lock.** With `FOR UPDATE` taken out, the parallel approval
   test fails; with it back, it passes. `race.py` now shows the same thing live: 5 of 20 approvals pass with the
   lock, all 20 pass without it.
5. **The form and the server wrote the limits differently** (`₹30000.00` and `₹30,000.00`). Both use the Indian
   format now.
6. **Unit tests could not find the approve and pay calls.** The dialog closes with an animation first. The tests now
   wait for the call.
7. **An E2E check matched two elements** on the claim page. It now looks only at the status label.
8. **17 database tests failed after row-level security was turned on.** The tests used sessions with no user, so
   they saw no claims and could not insert any. Each test now says which person it acts as.
9. **The query counting test counted one query too many** because of the `set_config` call. It now skips that call.
10. **The edit form was sometimes filled before the claim had loaded** in the E2E test. The form now shows only
    after loading.
11. **A wrong bill type in the claim form showed no message.** Checking the file is async, and Angular did not
    redraw after it. The page now reads the bills from a signal. Found by a unit test.
12. **The PWA test failed about 2 times in 5.** It went offline as soon as `index.html` was cached, while the
    JavaScript files were still downloading. It now waits for every file listed in `ngsw.json`; 60 runs in a row
    passed after that.
13. **The server wrote amounts above one lakh the Western way** (`₹200,000.00`), the website the Indian way
    (`₹2,00,000.00`). Found while writing `race.py`. The server now uses Indian grouping too, with a test.

Left out on purpose: the dark mode and the extra screens of LeaveDesk, because the workshop plan does not ask for
them.

## Limits

- Emails are a stub, and one can be sent twice if the server stops between sending and saving.
- The receipt type is read from the first bytes of the file; the file itself is not scanned for viruses.
- When a bill is replaced or its line is removed, the database row goes but the old file stays on disk.
- The cost of row-level security on the queries is not measured: `perf.py` runs as the table owner, which skips it.
- The PWA keeps only the app's files. Nothing can be sent or approved offline.
- Searching for a word that is in most titles is still slow (9 ms on 200,000 claims), because almost every row matches.
- The full E2E flow uses real budget, so it only runs about 7 times a month on the same data.
