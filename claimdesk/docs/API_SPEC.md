# ClaimDesk API specification

Base URL `http://localhost:8000`. Swagger is at `/docs`. All routes except login and health need
`Authorization: Bearer <token>`. Money is sent and returned as a string with 2 decimals, like `"1250.00"`, so it
never goes through a float.

## Endpoints

| Method | Path | Who | Request | Success | Errors |
|---|---|---|---|---|---|
| POST | /auth/login | Anyone | email, password | 200 token | 401, 422 |
| GET | /auth/me | Signed in | - | 200 user with role | 401 |
| POST | /claims | Signed in | title, lines | 201 DRAFT claim | 401, 422 |
| GET | /claims | Signed in | query: view (mine, team, finance), status, q, limit, cursor | 200 page | 400, 401, 403, 422 |
| GET | /claims/{id} | Owner, their manager, finance | - | 200 claim | 401, 404 |
| GET | /claims/{id}/history | Owner, their manager, finance | - | 200 list of steps, oldest first | 401, 404 |
| PUT | /claims/{id} | Owner | title, lines (kept lines have their id), optional version | 200 claim | 401, 403, 404, 409, 422 |
| POST | /claims/{id}/lines/{line_id}/receipt | Owner | multipart `file` | 200 claim | 401, 403, 404, 409, 422 |
| GET | /claims/{id}/lines/{line_id}/receipt | Owner, their manager, finance | - | 200 the file | 401, 404 |
| POST | /claims/{id}/submit | Owner | - | 200 claim | 401, 403, 404, 409, 422 |
| POST | /claims/{id}/approve | Manager, then finance | optional version | 200 claim | 401, 403, 404, 409 |
| POST | /claims/{id}/return | Manager or finance | note, optional version | 200 claim | 401, 403, 404, 409, 422 |
| POST | /claims/{id}/reject | Manager or finance | note, optional version | 200 claim | 401, 403, 404, 409, 422 |
| POST | /claims/{id}/pay | Finance | optional `Idempotency-Key` header | 200 claim | 401, 403, 404, 409 |
| GET | /budgets | Finance | query: month, for example 2026-12 | 200 budget of each department | 401, 403, 422 |
| GET | /notifications | Self | query: unread, limit, cursor | 200 page, unread first | 400, 401 |
| POST | /notifications/{id}/read | Owner | - | 200 notification | 401, 404 |
| POST | /notifications/read-all | Self | - | 200 count | 401 |
| GET | /notifications/stream | Self | token header or `access_token` query | SSE stream | 401 |
| GET | /health | Anyone | - | 200 | - |

Notes

- `view=mine` (default) gives your own claims. `view=team` is for managers and gives the claims of their team.
  `view=finance` is for finance and gives everyone's claims except their own.
- The queues are lists with a status: manager `view=team&status=SUBMITTED`, finance approvals
  `view=finance&status=MANAGER_APPROVED`, payments `view=finance&status=APPROVED`.
- Lists are newest first. A page is `{"items": [...], "next_cursor": "..." or null}`. Pass `next_cursor` back as `cursor`.
- `q` searches the titles, at most 100 characters, case ignored, anywhere in the title. `%` and `_` are plain characters.
- A claim that exists but that you are not allowed to see is 404, so ids cannot be guessed.
- A receipt is PDF, PNG or JPEG, at most 5 MB. The type is read from the file's first bytes. The file is saved with
  a random name outside the web folder and downloaded as an attachment.
- The same `Idempotency-Key` from the same finance person returns the first payment again.
- Five wrong passwords lock the account for 15 minutes. The answer is the same 401.
- The stream also accepts the token in the query because the browser's EventSource cannot send headers.

## Schemas

- Login response: `{"access_token", "token_type", "user": {"id", "name", "email", "department", "role"}}`
- Line in: `id` (only for a kept line), `category`, `spent_on`, `description`, `amount`
- Claim: `id, employee_id, employee_name, department, title, status, total, needs_finance, note, version, created_at, lines`
- Line: `id, category, spent_on, description, amount, receipt` (`file_name, content_type, size` or null)
- Budget: `department, year, month, amount, used, remaining`
- Notification: `id, event, message, claim_id, read, created_at`
- History step: `action` (CREATED, SUBMITTED, MANAGER_APPROVED, APPROVED, RETURNED, REJECTED, PAID), `actor_name, note, at`

## Errors

Every error has the same shape:

```json
{"error": {"code": "BUDGET_EXCEEDED", "message": "only ₹20,000.00 is left in the Engineering budget this month", "details": []}}
```

| Status | Codes |
|---|---|
| 400 | BAD_REQUEST |
| 401 | NOT_AUTHENTICATED, LOGIN_FAILED |
| 403 | NOT_ALLOWED |
| 404 | NOT_FOUND |
| 409 | DUPLICATE_RECEIPT, INVALID_TRANSITION, STALE_CLAIM, BUDGET_EXCEEDED |
| 422 | VALIDATION_ERROR, INVALID_CLAIM, POLICY_VIOLATION, INVALID_RECEIPT |
| 500 | SERVER_ERROR |
| 503 | TRY_AGAIN (database lock or timeout) |

## Acceptance criteria

| # | Given / when | Then | Test |
|---|---|---|---|
| A1 | Right email and password | 200, a token and the role | `test_login_and_me`, `test_roles_come_back` |
| A2 | Wrong password or unknown email | 401 with the same answer | `test_wrong_password_and_unknown_email_look_the_same` |
| A3 | Five wrong passwords | locked, same 401 | `test_account_locks_after_five_wrong_passwords` |
| A4 | No token or a broken token | 401 | `test_routes_need_a_token`, `test_bad_tokens` |
| A5 | Valid claim | 201, DRAFT, total of the lines | `test_create_gives_a_draft` |
| A6 | Bad amount, short text, policy broken, wrong category | 422 | `test_bad_claims_are_422`, `test_short_title_is_422` |
| A7 | Read a claim: owner, manager, finance / others / missing | 200 / 404 / 404 | `test_who_can_read_a_claim` |
| A8 | Edit a draft, kept lines keep their id | 200 | `test_edit_a_draft` |
| A9 | Edit with an old version / by someone else / after submit | 409 / 403 / 409 | `test_edit_with_an_old_version_is_409`, `test_only_the_owner_edits`, `test_submitted_claim_cannot_be_edited` |
| A10 | Lists: mine, team, finance, status, pages | right claims, newest first | `test_lists_mine_team_and_finance`, `test_list_pages` |
| A11 | Team list as employee, finance list as manager | 403 | `test_views_are_checked` |
| A12 | Upload a receipt, folders in the name | 200, only the file name kept | `test_upload_a_receipt` |
| A13 | Wrong type, too big | 422 | `test_wrong_type_empty_and_big_files_are_422` |
| A14 | Same file twice | 409 | `test_same_file_twice_is_409` |
| A15 | Upload by the manager / someone else | 403 / 404 | `test_only_the_owner_uploads` |
| A16 | Manager downloads a receipt | the file, as an attachment | `test_manager_downloads_the_receipt` |
| A17 | Submit without a needed receipt | 422, then 200 after the upload | `test_submit_needs_the_receipts` |
| A18 | Claim up to ₹25,000 approved by the manager | APPROVED, budget used | `test_small_claim_approved_by_the_manager` |
| A19 | Claim above ₹25,000 | MANAGER_APPROVED, then finance approves | `test_big_claim_goes_to_finance` |
| A20 | Wrong person decides | 403 or 404 | `test_only_the_right_people_decide` |
| A21 | Return, fix, submit again | RETURNED, then SUBMITTED | `test_return_then_submit_again` |
| A22 | Reject without a note | 422 | `test_reject_needs_a_note` |
| A23 | Decide twice, old version | 409 | `test_decide_twice_is_409`, `test_approve_with_an_old_version_is_409` |
| A24 | Approval over the budget | 409 BUDGET_EXCEEDED | `test_finance_approval_over_the_budget_is_409` |
| A25 | Same payment twice with a key | one payment, same answer | `test_pay_is_idempotent` |
| A26 | Pay a claim that isn't approved, pay as a manager | 409 / 403 | `test_pay_only_approved_claims_and_only_finance` |
| A27 | Payments queue | APPROVED, then PAID | `test_payments_queue` |
| A28 | Finance and their own claim | not in their queue, can't approve | `test_finance_does_not_see_own_claims_in_the_queue` |
| A29 | Budgets: finance / employee / bad month | 200 / 403 / 422 | `test_budgets` |
| A30 | Person without a manager submits | 422 | `test_manager_without_a_manager_cannot_submit` |
| A31 | Each action | notifier queued as a background task | `test_actions_queue_the_notifier`, `test_failed_action_queues_nothing` |
| A32 | Notifications list | unread first, pages, read one, read all | `test_unread_come_first`, `test_pages_and_read_all`, `test_cannot_read_someone_elses` |
| A33 | New notification | pushed on the stream of that user only | `test_stream_sends_only_your_own`, `test_new_notification_reaches_the_stream` |
| A34 | Broken JSON or cursor, huge numbers, NUL character | 400 / 422 | `test_broken_json_and_cursor_are_400`, `test_huge_numbers_and_nul_characters_are_refused` |
| A35 | Any request | X-Request-ID header and one log line | `test_every_response_has_a_request_id` |
| A36 | History of a claim: owner, manager, finance / others | every step with who did it / 404 | `test_history_shows_who_did_what` |
| A37 | Search titles with `q` | only matching claims, in any case | `test_search_by_title` |

## Plan

1. Settings and password/token helpers
2. Error handlers and middleware
3. Login
4. Claim endpoints and receipt upload
5. Approve, return, reject, pay
6. Notification endpoints and stream
7. Tests for A1 to A35
8. Dockerfile and compose

## Changes

| When | Change |
|---|---|
| Day 3 | Pay takes an `Idempotency-Key`; budgets are checked under a lock |
| After Day 4 | `GET /claims/{id}/history`, `q` on `GET /claims`; the database also checks who can see a claim (row-level security) |
