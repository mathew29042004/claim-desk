# Query plans

Measured with `backend/perf.py` on PostgreSQL 17 in Docker: 200,000 claims (made with `generate_series`), 5,000
employees, 3,960 submitted claims and 1,980 waiting for finance. Titles look like "Train tickets Mumbai 12345", so
a search finds real words. Each query runs once first, so the data is already in memory. Times change a little from
run to run; the number of buffers (8 kB pages read) is steadier. "Before" is the database after migration 0001,
"after" is after all migrations.

| Query | Before | After | Buffers before | Buffers after | Index |
|---|---|---|---|---|---|
| My claims | 3.999 ms | 0.016 ms | 2441 | 23 | `ix_claims_employee` (composite) |
| Manager's queue | 4.726 ms | 0.092 ms | 2549 | 248 | `ix_claims_submitted` (partial) |
| Finance queue | 4.605 ms | 0.017 ms | 2441 | 23 | `ix_claims_finance` (partial) |
| Search, one claim | 26.953 ms | 1.143 ms | 2441 | 102 | `ix_claims_title_trgm` (GIN, pg_trgm) |
| Search, common word | 24.844 ms | 9.040 ms | 2441 | 2411 | `ix_claims_title_trgm` (GIN, pg_trgm) |

## My claims

`employee_id` comes first because it is compared with `=`. `created_at DESC, id DESC` is the sort order of the list,
so the index already gives the rows in the right order and PostgreSQL stops after 20. `id` makes the order the same
every time when two claims have the same time.

Before:

```
Limit  (cost=4868.15..4870.45 rows=20 width=96) (actual time=3.169..3.989 rows=20 loops=1)
  Buffers: shared hit=2441
  ->  Gather Merge  (cost=4868.15..4870.91 rows=24 width=96) (actual time=3.169..3.987 rows=20 loops=1)
        Workers Planned: 1
        Workers Launched: 1
        Buffers: shared hit=2441
        ->  Sort  (cost=3868.14..3868.20 rows=24 width=96) (actual time=2.388..2.388 rows=12 loops=2)
              Sort Key: created_at DESC, id DESC
              Sort Method: quicksort  Memory: 27kB
              Buffers: shared hit=2441
              Worker 0:  Sort Method: quicksort  Memory: 27kB
              ->  Parallel Seq Scan on claims  (cost=0.00..3867.59 rows=24 width=96) (actual time=0.095..2.340 rows=20 loops=2)
                    Filter: (employee_id = 2500)
                    Rows Removed by Filter: 99980
                    Buffers: shared hit=2397
Planning Time: 0.024 ms
Execution Time: 3.999 ms
```

After:

```
Limit  (cost=0.42..82.70 rows=20 width=96) (actual time=0.007..0.012 rows=20 loops=1)
  Buffers: shared hit=23
  ->  Index Scan using ix_claims_employee on claims  (cost=0.42..164.99 rows=40 width=96) (actual time=0.007..0.011 rows=20 loops=1)
        Index Cond: (employee_id = 2500)
        Buffers: shared hit=23
Planning Time: 0.015 ms
Execution Time: 0.016 ms
```

## Manager's queue

The index only has SUBMITTED rows, about 2% of the table, so it is small. `employee_id` comes first because the
query looks up each person in the team. The first try used one index on `status` for all the waiting claims; the
manager's queue still read about 2,000 buffers, because it had to look at every submitted claim and throw away the
ones of other teams. A partial index with `employee_id` first fixed it.

Before:

```
Limit  (cost=4938.17..4940.47 rows=20 width=96) (actual time=3.965..4.703 rows=20 loops=1)
  Buffers: shared hit=2549
  ->  Gather Merge  (cost=4938.17..4940.93 rows=24 width=96) (actual time=3.965..4.702 rows=20 loops=1)
        Workers Planned: 1
        Workers Launched: 1
        Buffers: shared hit=2549
        ->  Sort  (cost=3938.16..3938.22 rows=24 width=96) (actual time=3.029..3.030 rows=10 loops=2)
              Sort Key: claims.created_at DESC, claims.id DESC
              Sort Method: top-N heapsort  Memory: 30kB
              Buffers: shared hit=2549
              Worker 0:  Sort Method: quicksort  Memory: 25kB
              ->  Hash Join  (cost=63.61..3937.61 rows=24 width=96) (actual time=1.325..3.004 rows=49 loops=2)
                    Hash Cond: (claims.employee_id = employees.id)
                    Buffers: shared hit=2534
                    ->  Parallel Seq Scan on claims  (cost=0.00..3867.59 rows=2443 width=96) (actual time=0.028..2.866 rows=1980 loops=2)
                          Filter: (status = 'SUBMITTED'::text)
                          Rows Removed by Filter: 98020
                          Buffers: shared hit=2397
                    ->  Hash  (cost=63.00..63.00 rows=49 width=8) (actual time=0.035..0.035 rows=49 loops=2)
                          Buckets: 1024  Batches: 1  Memory Usage: 10kB
                          Buffers: shared hit=106
                          ->  Bitmap Heap Scan on employees  (cost=4.66..63.00 rows=49 width=8) (actual time=0.013..0.030 rows=49 loops=2)
                                Recheck Cond: (manager_id = 7)
                                Heap Blocks: exact=49
                                Buffers: shared hit=106
                                ->  Bitmap Index Scan on ix_employees_manager_id  (cost=0.00..4.65 rows=49 width=0) (actual time=0.009..0.009 rows=49 loops=2)
                                      Index Cond: (manager_id = 7)
                                      Buffers: shared hit=8
Planning:
  Buffers: shared hit=3
Planning Time: 0.079 ms
Execution Time: 4.726 ms
```

After:

```
Limit  (cost=363.09..363.14 rows=20 width=96) (actual time=0.075..0.076 rows=20 loops=1)
  Buffers: shared hit=248
  ->  Sort  (cost=363.09..363.19 rows=39 width=96) (actual time=0.075..0.075 rows=20 loops=1)
        Sort Key: claims.created_at DESC, claims.id DESC
        Sort Method: top-N heapsort  Memory: 30kB
        Buffers: shared hit=248
        ->  Nested Loop  (cost=4.94..362.06 rows=39 width=96) (actual time=0.011..0.063 rows=98 loops=1)
              Buffers: shared hit=248
              ->  Bitmap Heap Scan on employees  (cost=4.66..63.00 rows=49 width=8) (actual time=0.007..0.017 rows=49 loops=1)
                    Recheck Cond: (manager_id = 7)
                    Heap Blocks: exact=49
                    Buffers: shared hit=51
                    ->  Bitmap Index Scan on ix_employees_manager_id  (cost=0.00..4.65 rows=49 width=0) (actual time=0.004..0.004 rows=49 loops=1)
                          Index Cond: (manager_id = 7)
                          Buffers: shared hit=2
              ->  Index Scan using ix_claims_submitted on claims  (cost=0.28..6.09 rows=1 width=96) (actual time=0.001..0.001 rows=2 loops=49)
                    Index Cond: (employee_id = employees.id)
                    Buffers: shared hit=197
Planning:
  Buffers: shared hit=11
Planning Time: 0.086 ms
Execution Time: 0.092 ms
```

## Finance queue

Finance looks at claims waiting for their approval (MANAGER_APPROVED) or for the payment (APPROVED). The partial
index only has those two statuses, about 2% of the table. `status` comes first because it is compared with `=`.

Before:

```
Limit  (cost=4897.77..4900.07 rows=20 width=96) (actual time=3.827..4.596 rows=20 loops=1)
  Buffers: shared hit=2441
  ->  Gather Merge  (cost=4897.77..5028.18 rows=1134 width=96) (actual time=3.826..4.591 rows=20 loops=1)
        Workers Planned: 1
        Workers Launched: 1
        Buffers: shared hit=2441
        ->  Sort  (cost=3897.76..3900.60 rows=1134 width=96) (actual time=3.079..3.080 rows=15 loops=2)
              Sort Key: created_at DESC, id DESC
              Sort Method: top-N heapsort  Memory: 30kB
              Buffers: shared hit=2441
              Worker 0:  Sort Method: top-N heapsort  Memory: 30kB
              ->  Parallel Seq Scan on claims  (cost=0.00..3867.59 rows=1134 width=96) (actual time=0.035..2.955 rows=990 loops=2)
                    Filter: (status = 'MANAGER_APPROVED'::text)
                    Rows Removed by Filter: 99010
                    Buffers: shared hit=2397
Planning Time: 0.020 ms
Execution Time: 4.605 ms
```

After:

```
Limit  (cost=0.28..31.32 rows=20 width=96) (actual time=0.006..0.013 rows=20 loops=1)
  Buffers: shared hit=23
  ->  Index Scan using ix_claims_finance on claims  (cost=0.28..3259.18 rows=2100 width=96) (actual time=0.006..0.012 rows=20 loops=1)
        Index Cond: (status = 'MANAGER_APPROVED'::text)
        Buffers: shared hit=23
Planning Time: 0.015 ms
Execution Time: 0.017 ms
```

## Search on the title

Finance and managers can search the claim titles (`GET /claims?q=mumbai`). The query is `title ILIKE '%mumbai%'`.
A normal B-tree index cannot help when the text starts with `%`, so before it read the whole table. `pg_trgm` cuts
every title into pieces of 3 letters, and a GIN index on those pieces finds the titles that have all the pieces of
the search.

It helps a lot when the search is narrow: one claim went from 26.953 ms to 1.143 ms and from 2441 to
102 buffers. For a common word that is in 1 of 8 titles it is faster (24.844 ms to 9.040 ms) but still reads almost every
page (2411 buffers), because those titles are spread over the whole table and all of them are sorted to find the newest
20. We kept it, because people usually search for something narrow, like a city and a number.

Before, one claim:

```
Limit  (cost=5161.93..5163.31 rows=12 width=96) (actual time=26.168..26.944 rows=1 loops=1)
  Buffers: shared hit=2441
  ->  Gather Merge  (cost=5161.93..5163.31 rows=12 width=96) (actual time=26.168..26.943 rows=1 loops=1)
        Workers Planned: 1
        Workers Launched: 1
        Buffers: shared hit=2441
        ->  Sort  (cost=4161.92..4161.95 rows=12 width=96) (actual time=25.393..25.393 rows=0 loops=2)
              Sort Key: created_at DESC, id DESC
              Sort Method: quicksort  Memory: 25kB
              Buffers: shared hit=2441
              Worker 0:  Sort Method: quicksort  Memory: 25kB
              ->  Parallel Seq Scan on claims  (cost=0.00..4161.71 rows=12 width=96) (actual time=13.735..25.351 rows=0 loops=2)
                    Filter: ((employee_id <> 4) AND (title ~~* '%mumbai 12345%'::text))
                    Rows Removed by Filter: 100000
                    Buffers: shared hit=2397
Planning Time: 0.074 ms
Execution Time: 26.953 ms
```

After, one claim:

```
Limit  (cost=191.06..191.11 rows=20 width=96) (actual time=1.113..1.113 rows=1 loops=1)
  Buffers: shared hit=102
  ->  Sort  (cost=191.06..191.11 rows=20 width=96) (actual time=1.113..1.113 rows=1 loops=1)
        Sort Key: created_at DESC, id DESC
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=102
        ->  Bitmap Heap Scan on claims  (cost=115.81..190.62 rows=20 width=96) (actual time=1.110..1.110 rows=1 loops=1)
              Recheck Cond: (title ~~* '%mumbai 12345%'::text)
              Filter: (employee_id <> 4)
              Heap Blocks: exact=1
              Buffers: shared hit=102
              ->  Bitmap Index Scan on ix_claims_title_trgm  (cost=0.00..115.80 rows=20 width=0) (actual time=1.108..1.108 rows=1 loops=1)
                    Index Cond: (title ~~* '%mumbai 12345%'::text)
                    Buffers: shared hit=101
Planning:
  Buffers: shared hit=1
Planning Time: 0.050 ms
Execution Time: 1.143 ms
```

Before, common word:

```
Limit  (cost=5509.48..5511.78 rows=20 width=96) (actual time=24.030..24.835 rows=20 loops=1)
  Buffers: shared hit=2441
  ->  Gather Merge  (cost=5509.48..7012.41 rows=13069 width=96) (actual time=24.030..24.834 rows=20 loops=1)
        Workers Planned: 1
        Workers Launched: 1
        Buffers: shared hit=2441
        ->  Sort  (cost=4509.47..4542.14 rows=13069 width=96) (actual time=23.292..23.293 rows=14 loops=2)
              Sort Key: created_at DESC, id DESC
              Sort Method: top-N heapsort  Memory: 30kB
              Buffers: shared hit=2441
              Worker 0:  Sort Method: top-N heapsort  Memory: 30kB
              ->  Parallel Seq Scan on claims  (cost=0.00..4161.71 rows=13069 width=96) (actual time=0.180..22.383 rows=12375 loops=2)
                    Filter: ((employee_id <> 4) AND (title ~~* '%mumbai%'::text))
                    Rows Removed by Filter: 87625
                    Buffers: shared hit=2397
Planning Time: 0.059 ms
Execution Time: 24.844 ms
```

After, common word:

```
Limit  (cost=3510.06..3510.11 rows=20 width=96) (actual time=9.012..9.014 rows=20 loops=1)
  Buffers: shared hit=2411
  ->  Sort  (cost=3510.06..3565.61 rows=22218 width=96) (actual time=9.012..9.013 rows=20 loops=1)
        Sort Key: created_at DESC, id DESC
        Sort Method: top-N heapsort  Memory: 30kB
        Buffers: shared hit=2411
        ->  Bitmap Heap Scan on claims  (cost=188.52..2918.85 rows=22218 width=96) (actual time=1.541..7.598 rows=24750 loops=1)
              Recheck Cond: (title ~~* '%mumbai%'::text)
              Filter: (employee_id <> 4)
              Heap Blocks: exact=2376
              Buffers: shared hit=2411
              ->  Bitmap Index Scan on ix_claims_title_trgm  (cost=0.00..182.97 rows=22222 width=0) (actual time=1.419..1.420 rows=24750 loops=1)
                    Index Cond: (title ~~* '%mumbai%'::text)
                    Buffers: shared hit=35
Planning:
  Buffers: shared hit=1
Planning Time: 0.041 ms
Execution Time: 9.040 ms
```

## OFFSET or keyset

Page 96 of an employee with 2,000 claims.

| | Time | Buffers |
|---|---|---|
| OFFSET 1900 | 0.373 ms | 33 |
| Keyset | 0.013 ms | 5 |

OFFSET reads all 2,000 rows, sorts them and throws 1,900 away. Keyset starts from the last row of the previous page,
so the condition goes into the index and it reads only the 20 rows it needs. The API uses keyset: `next_cursor` is
the time and id of the last row.

OFFSET:

```
Limit  (cost=2621.05..2621.10 rows=20 width=96) (actual time=0.349..0.350 rows=20 loops=1)
  Buffers: shared hit=33
  ->  Sort  (cost=2616.30..2621.48 rows=2073 width=96) (actual time=0.275..0.314 rows=1920 loops=1)
        Sort Key: created_at DESC, id DESC
        Sort Method: quicksort  Memory: 314kB
        Buffers: shared hit=33
        ->  Bitmap Heap Scan on claims  (cost=60.49..2502.11 rows=2073 width=96) (actual time=0.032..0.107 rows=2000 loops=1)
              Recheck Cond: (employee_id = 101)
              Heap Blocks: exact=21
              Buffers: shared hit=33
              ->  Bitmap Index Scan on ix_claims_employee  (cost=0.00..59.97 rows=2073 width=0) (actual time=0.029..0.029 rows=2000 loops=1)
                    Index Cond: (employee_id = 101)
                    Buffers: shared hit=12
Planning Time: 0.016 ms
Execution Time: 0.373 ms
```

Keyset:

```
Limit  (cost=0.42..8.44 rows=1 width=96) (actual time=0.007..0.008 rows=20 loops=1)
  Buffers: shared hit=5
  ->  Index Scan using ix_claims_employee on claims  (cost=0.42..8.44 rows=1 width=96) (actual time=0.006..0.007 rows=20 loops=1)
        Index Cond: ((employee_id = 101) AND (ROW(created_at, id) < ROW('2020-04-11 00:00:00+00'::timestamp with time zone, 101)))
        Buffers: shared hit=5
Planning Time: 0.018 ms
Execution Time: 0.013 ms
```

## Concurrency

`test_parallel_approvals_cannot_overspend` approves two claims of ₹4,000 at the same moment with ₹5,000 left in the
budget. With `FOR UPDATE` on the budget row one of them is refused. When the lock is taken out of `_budget_row`, both
are approved and the test fails.

`test_parallel_payments_pay_once` pays the same claim from two finance people at the same moment. Only one payment
row is saved, because `payments.claim_id` is unique and the claim version is checked.

## Race demo: two approvals at the same moment

`backend/race.py` makes its own database, `claimdesk_race`, and leaves only ₹50,000 in Engineering's budget for
this month. 20 claims of ₹10,000 wait for Arjun. It starts the real API and sends all 20 approvals at the same
moment (the threads wait at a barrier first). Then it runs the same race again without the lock: read `used`,
check, write `used + 10000`, with no `FOR UPDATE`.

```
== 1. the real API: 20 approvals of ₹10,000 at the same moment, ₹50,000 left
   approved:            5
   refused, no budget:  15
   other answers:       0
   budget left:         ₹0.00

== 2. the same race without the lock: read, check, write, 20 at once
   approved:            20  (₹2,00,000.00 given out)
   refused, no budget:  0
   budget left:         ₹40,000.00
   used, in the books:  ₹10,000.00
```

The same numbers came out in 3 runs out of 3.

- **With the lock** each approval waits at `SELECT ... FOR UPDATE` on the budget row until the one before it
  commits, then reads the new `used`. Exactly 5 fit, the other 15 get `409 BUDGET_EXCEEDED`.
- **Without the lock** all 20 read the same `used` before anyone writes, so all 20 pass the check, and each write
  replaces the one before it (a lost update). ₹2,00,000 was approved from ₹50,000, and the books show ₹10,000.
- The CHECK `used <= amount` does not catch this, because every single write is inside the budget. Only the lock
  does.

## Row-level security

`perf.py` runs as `claim_owner`, the owner of the tables, so the row-level security policies (migration 0005) are not
used in these plans. See `SCHEMA.md`.
