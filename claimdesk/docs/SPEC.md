# ClaimDesk - Specification

ClaimDesk is a small app where employees claim back money they spent for work. An employee files a claim with
expense lines and receipts, the manager approves it, finance also approves claims above ₹25,000, and finance
marks it paid from the department's monthly budget.

This document covers Capstone 1 (the claim rules). The API is in `API_SPEC.md`, the database in `SCHEMA.md`
and the screens in `UI_SPEC.md`.

## 1. Entities

| Entity | Fields |
|---|---|
| Employee | id, name, email, department, role (EMPLOYEE, MANAGER, FINANCE), manager id |
| Claim | id, employee, title, expense lines, status, note, version, created at. Total = sum of the line amounts |
| ExpenseLine | id, category (TRAVEL, HOTEL, MEALS, OFFICE), date spent, description, amount, receipt |
| Receipt | file name, file type, size, SHA-256 of the file, stored name |
| Budget | department, year, month, amount, used. Remaining = amount - used |
| Payment | claim, amount, paid by, paid at |
| Notification | id, recipient, event, message, claim, read flag, created at |

Money is always a `Decimal` with 2 decimal places, never a float.

### Status workflow

```
DRAFT ──submit──> SUBMITTED ──manager approves, total <= ₹25,000──> APPROVED ──finance pays──> PAID
                     │      └─manager approves, total > ₹25,000──> MANAGER_APPROVED ──finance approves──> APPROVED
                     │                                                  │
                     ├──return──> RETURNED ──edit and submit again──> SUBMITTED
                     └──reject──> REJECTED                              (finance can also return or reject)
```

| From | Allowed next status |
|---|---|
| DRAFT | SUBMITTED |
| RETURNED | SUBMITTED |
| SUBMITTED | MANAGER_APPROVED, APPROVED, RETURNED, REJECTED |
| MANAGER_APPROVED | APPROVED, RETURNED, REJECTED |
| APPROVED | PAID |
| REJECTED, PAID | nothing, they are final |

### Who is notified

| Event | Employee | Manager | Finance team |
|---|---|---|---|
| Submitted | yes | yes | no |
| Approved by the manager, waiting for finance | yes | no | yes |
| Approved | yes | no | yes (to pay it) |
| Returned | yes | no | no |
| Rejected | yes | no | no |
| Paid | yes | no | no |

## 2. Functional requirements

**FR-1 Create and edit a claim**
- Given Divya, when she creates a claim with a title and expense lines, then a DRAFT claim is saved with the total of the lines.
- Given a DRAFT or RETURNED claim, when Divya edits the title or the lines, then it is saved. Lines she keeps keep their receipt.
- Given a claim in any other status, when anyone edits it, then it is refused as an invalid transition.
- Given someone else's claim, when Divya edits it, then it is refused.

**FR-2 Expense lines**
- Given a title shorter than 3 or longer than 100 characters, then the claim is refused.
- Given a description shorter than 3 or longer than 200 characters, then the line is refused.
- Given an amount of zero, a negative amount or more than 2 decimal places, then the line is refused.
- Given more than 20 lines, then the claim is refused.

**FR-3 Expense policies (per category)**

| Category | Most per line | Receipt needed |
|---|---|---|
| TRAVEL | ₹30,000 | always |
| HOTEL | ₹8,000 | always |
| MEALS | ₹1,500 | above ₹500 |
| OFFICE | ₹5,000 | always |

- Given a line above the limit of its category, then it is refused by the policy.
- Given a date in the future or more than 60 days ago, then the line is refused by the policy.

**FR-4 Receipts**
- Given a PDF, PNG or JPEG file up to 5 MB, when Divya uploads it for a line of her DRAFT or RETURNED claim, then it is saved on that line.
- Given an empty file, a file over 5 MB, or any other type, then it is refused. The type is read from the first bytes of the file, not from its name.
- Given a line that already has a receipt, when a new one is uploaded, then the new one replaces it.

**FR-5 Duplicate receipts**
- Given Divya already uploaded a file (on any of her claims), when she uploads the same file again, then it is refused as a duplicate. Files are compared by their SHA-256.

**FR-6 Submit**
- Given a DRAFT or RETURNED claim with valid lines and the receipts the policies ask for, when Divya submits it, then it becomes SUBMITTED.
- Given a claim with no lines, or a line without a needed receipt, then it is refused.
- Given an employee without a manager, when they submit, then it is refused because nobody could approve it.

**FR-7 Manager decision**
- Given a SUBMITTED claim of ₹25,000 or less, when the employee's manager approves it, then it becomes APPROVED.
- Given a SUBMITTED claim above ₹25,000, when the employee's manager approves it, then it becomes MANAGER_APPROVED.
- Given a SUBMITTED claim, when the manager returns it with a note, then it becomes RETURNED and the employee can fix it.
- Given a SUBMITTED claim, when the manager rejects it with a note, then it becomes REJECTED.
- Given someone who is not the employee's manager, when they decide, then it is refused.

**FR-8 Finance decision**
- Given a MANAGER_APPROVED claim, when someone from finance approves it, then it becomes APPROVED.
- Given a MANAGER_APPROVED claim, when finance returns or rejects it with a note, then it becomes RETURNED or REJECTED.
- Given a claim of a finance person, when the same person tries to approve or pay it, then it is refused.
- Given no note, when anyone returns or rejects, then it is refused.

**FR-9 Department budget**
- Each department has a monthly budget. When a claim becomes APPROVED, its total is taken from the budget of the
  employee's department for the current month.
- Given ₹10,000 left in the budget, when a claim of ₹12,000 is approved, then it is refused for the budget.
- Given two approvals at the same moment that together are more than what is left, then only one of them gets through.

**FR-10 Pay**
- Given an APPROVED claim, when finance pays it, then it becomes PAID and a payment is saved.
- Given a claim that is not APPROVED, when finance pays it, then it is refused.
- Given the same payment sent twice, then only one payment is saved.

**FR-11 Notifications**
- Given any event in the table above, when it succeeds, then everyone in that row gets a notification, sent at the same time.
- Given the action fails, then nobody is notified.

**FR-12 Audit**
- Given any service call, when it finishes or fails, then one log line has the action, result and time taken.
  The claim details are not logged.

## 3. Edge cases and validation rules

| # | Case | Result |
|---|---|---|
| E1 | Amount with 3 decimals, zero or negative | `InvalidClaimError` |
| E2 | Line above the category limit | `PolicyViolationError` |
| E3 | Expense date in the future or older than 60 days | `PolicyViolationError` |
| E4 | Submitting without a needed receipt | `PolicyViolationError` |
| E5 | Same receipt file uploaded twice | `DuplicateReceiptError` |
| E6 | Receipt not PDF/PNG/JPEG, empty or over 5 MB | `InvalidReceiptError` |
| E7 | Editing, submitting or deciding a claim in the wrong status | `InvalidTransitionError` |
| E8 | Approving more than the budget has left | `BudgetExceededError` |
| E9 | Someone else's claim, or the wrong approver | `NotAllowedError` |
| E10 | Employee without a manager submits | `InvalidClaimError` |
| E11 | Claim of exactly ₹25,000 | manager approval is enough |
| E12 | Two people decide the same claim at once | the second gets `StaleClaimError` |
| E13 | Return or reject without a note | `InvalidClaimError` |
| E14 | Finance approves or pays their own claim | `NotAllowedError` |

## 4. Task breakdown

| Task | Requirement | Code |
|---|---|---|
| Models and validators | FR-1, FR-2, E1 | `domain/models.py` |
| Status workflow | E7 | `domain/workflow.py` |
| Expense policies and budget | FR-3, FR-9, E2, E3, E8 | `domain/policies.py` |
| Receipt checks | FR-4, FR-5, E5, E6 | `domain/receipts.py` |
| Exceptions | all edge cases | `domain/exceptions.py` |
| Storage | FR-5, FR-9 | `domain/repository.py` |
| Create, edit, submit, approve, return, reject, pay | FR-1 to FR-10 | `domain/service.py` |
| Notifiers | FR-11 | `domain/notifications.py` |
| Audit and timer | FR-12 | `domain/audit.py` |
| Demo | all | `demo.py` |

## 5. Changes

| When | Change |
|---|---|
| Day 3 | Budget checked under a lock, duplicate receipts also blocked by the database, payments are idempotent |
| Day 4 | The same limits are checked in the claim form before sending, so the employee sees the problem at once (the server still checks) |
| After Day 4 | Every step of a claim is kept in its history with who did it; claims can be searched by title |
