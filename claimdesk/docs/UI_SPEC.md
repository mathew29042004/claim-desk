# ClaimDesk UI specification

## Screens

| Screen | Path | Who |
|---|---|---|
| Login | /login | Anyone |
| My claims | /claims | Signed in |
| New claim | /claims/new | Signed in |
| Claim | /claims/:id | Owner, their manager, finance |
| Edit claim | /claims/:id/edit | Owner, draft or returned only |
| Team approvals | /approvals/team | Managers, lazy loaded |
| Finance approvals | /approvals/finance | Finance, lazy loaded |
| Payments and budgets | /payments | Finance, lazy loaded |
| Side menu, top bar with bell | every page after login | Signed in |

The menu depends on the role: everyone has My claims and New claim, managers also get Team approvals, finance also
gets Finance approvals and Payments.

## States

Every list has a loading, an empty and an error state (with Try again). Buttons are disabled while sending.

- **Login**: a coloured panel with the app's name and a small picture of a claim going through its steps, and the
  sign-in form. Email and password are required. A wrong
  login shows "Wrong email or password".
- **My claims**: a list of your claims with title, date, number of lines, status and total, status filter buttons, and
  Previous/Next pages. A returned or rejected claim shows the reviewer's note. This store is an NgRx SignalStore.
- **New claim / Edit claim**: a title and one or more expense lines (category, date, description, amount). Add line
  and Remove line, at most 20 lines. The total changes as you type (`computed()`, added in paise so there are no
  float errors). Each line shows its category limit and whether it needs a receipt. Above ₹25,000 it says finance
  will approve too. Checked before sending: title 3 to 100 characters, description 3 to 200, amount with at most 2
  decimals and above 0, category limit, date not in the future and not older than 60 days. An error from the server
  shows in the form and the form keeps its values. Each line has **Attach bill** for a photo, a screenshot or a PDF
  of the bill. The bills are uploaded right after the claim is saved, each to its own line. A summary box beside the lines shows the number of lines, how many need a receipt and the total. When editing,
  the form shows only after the claim has loaded. Saving goes to the claim page.
- **Claim**: the steps of the claim (Draft, Manager, Finance when above ₹25,000, Paid) with the current one marked,
  the lines with their receipts and the total. The owner of a draft or returned claim can upload or replace the bill
  of each line here too (with a progress bar, or by dropping the file on it), edit the claim and submit it.
  **View bill** opens the photo or PDF on screen, with Download, so the manager and finance can check it before
  approving. Lines that still need a receipt say so. A
  refused submit shows the server's message. A receipt can be downloaded by everyone who can see the claim. Below
  the lines, a History timeline shows every step with who did it, when, and the note.
- **Receipt upload**: PDF, PNG or JPEG, at most 5 MB, checked before sending; the server checks the real type again.
  A photo above 5 MB is made smaller in the browser first (longest side 2000 px, JPEG).
  A duplicate receipt shows the server's message.
- **Team approvals**: SUBMITTED claims of the manager's team. **Finance approvals**: MANAGER_APPROVED claims. Both have
  Approve, Return and Reject, which ask in a dialog; Return and Reject need a note. A search box filters by title
  (it waits until you stop typing). The title opens the claim to look at the receipts. The row goes away at once and comes back if the server refuses, for example when the budget is
  used up.
- **Payments and budgets**: APPROVED claims with Mark paid (asks first) and their total, a card for each department's
  budget in a chosen month (left, a bar, used of the budget), and the last 10 paid claims. The ready-to-pay list has
  the same title search. Each claim gets one `Idempotency-Key`, kept if
  the first try fails, so trying again cannot pay twice.
- **Bell**: badge with the unread count (`computed()`). The panel lists notifications; opening it marks them read.
  Empty text: "No notifications". A new one shows a snackbar, and the open page reloads.

## Rules

- The token is kept in sessionStorage. An interceptor adds it to each API call. A 401 goes to login.
- Guards keep employees out of the queues and payments, and managers out of the finance pages.
- The SSE stream opens after login and closes on logout.
- Money from the API is a string and is only turned into a number to show it, as `₹1,25,000.00`.
- Colours are set once at the top of `styles.css`: a dark side menu, indigo for buttons and the open page, and one
  colour for each status. The font is Inter.
- Works at 375 px and on desktop. On a phone the side menu becomes a bar at the bottom, and each table row becomes a
  card.
  Every field has a label and works with the keyboard.
- The bell's label says the count, for example "Notifications, 2 unread".
- **PWA**: the app can be added to a phone's home screen (`manifest.webmanifest`, icons). The Angular service worker
  keeps only the app's own files, so the app opens without the network, but claims and money always come from the
  server. The live stream skips the service worker. `index.html` and `ngsw.json` are sent with `no-cache` so a new
  version is picked up.

## Acceptance criteria

| # | Given / when | Then | Test |
|---|---|---|---|
| U1 | Right login | My claims opens and calls carry the token | Vitest, E2E |
| U2 | Wrong login | message, still on login | Vitest |
| U3 | Any call gives 401 | token removed, login opens | Vitest |
| U4 | Employee opens a queue or payments, manager opens a finance page | sent to My claims | Vitest, E2E |
| U5 | My claims: filter or page changes | the right page is loaded | Vitest |
| U6 | Amounts typed, line added or removed | total changes | Vitest, E2E |
| U7 | Short title, bad amount, line above the limit, future or old date | message, nothing sent | Vitest |
| U8 | Server refuses the claim | message in the form, values kept | Vitest |
| U9 | Edit a draft | kept lines keep their id, version sent | Vitest |
| U10 | Edit a submitted claim | refused | Vitest |
| U11 | Upload a receipt | progress shown, claim updated | Vitest, E2E |
| U12 | Wrong type, over 5 MB, duplicate | message, nothing sent / server message | Vitest |
| U13 | Submit without a receipt | server message shown | Vitest, E2E |
| U14 | Reviewer opens a claim | can download receipts, cannot upload or submit | Vitest, E2E |
| U15 | Approve and it works / fails | row gone / row back with the message | Vitest |
| U16 | Manager approves a claim above ₹25,000 | told it goes to finance | Vitest, E2E |
| U17 | Return or Reject without a note | "Write a note", nothing sent | Vitest |
| U18 | Back in a dialog | nothing sent | Vitest |
| U19 | Pay | Idempotency-Key sent, claim moves to paid | Vitest, E2E |
| U20 | Pay fails, then tried again | same key | Vitest |
| U21 | Budgets | each department and the used share; another month loads | Vitest |
| U22 | Notification arrives | snackbar, count goes up, page reloads | Vitest, E2E |
| U23 | Panel opened | all marked read | Vitest, E2E |
| U24 | One claim from draft to paid across three roles | full flow | Playwright |
| U25 | Manager returns, employee edits and submits again | back in the queue | Playwright |
| U26 | 375 px wide | page does not scroll sideways | Playwright |
| U27 | Claim page | history shows each step with who did it | Vitest |
| U28 | Search typed in a queue | list loads again with `q` (spaces trimmed) | Vitest |
| U29 | Offline after the first visit | the app still opens; manifest is served | Playwright |
| U30 | Bills attached in the new claim form | each one uploaded to its own line after saving | Vitest, E2E |
| U31 | Reviewer clicks View bill | photo or PDF shown, Download works | Vitest, E2E |

## Folders

`core/` (models, auth, interceptor, guards), `shared/` (money, policies, status label, list state, dialog),
`features/login`, `features/claims`, `features/approvals`, `features/payments`, `features/notifications`.
