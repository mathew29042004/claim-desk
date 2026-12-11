# ClaimDesk

Employees file expense claims with receipts, their manager approves them, finance also approves claims above
₹25,000, and finance marks them paid from the department's monthly budget. Python, FastAPI, PostgreSQL and Angular.

The documents are in `docs/`:

| Document | About |
|---|---|
| [SPEC.md](docs/SPEC.md) | claim rules (Day 1) |
| [API_SPEC.md](docs/API_SPEC.md) | REST API (Day 2) |
| [SCHEMA.md](docs/SCHEMA.md), [PERF.md](docs/PERF.md) | database and query plans (Day 3) |
| [UI_SPEC.md](docs/UI_SPEC.md) | screens (Day 4) |
| [AI_NOTES.md](docs/AI_NOTES.md) | AI usage log |

## Run everything

You need Docker Desktop.

1. Copy `.env.example` to `.env` and change the passwords and the secret.
2. `docker compose up --build`
3. Open http://localhost:8080 (Swagger is at http://localhost:8000/docs).

Demo users, all `@example.com`. The password is `CLAIMDESK_DEMO_PASSWORD` from `.env`.

| User | Role | Department | Manager |
|---|---|---|---|
| divya, karthik | employee | Engineering | arjun |
| priya | employee | Sales | meena |
| arjun, meena | manager | Engineering, Sales | suresh |
| suresh | manager | Management | none |
| lakshmi, farhan | finance | Finance | suresh |

Monthly budgets: Engineering ₹2,00,000, Sales ₹1,50,000, Management ₹1,00,000, Finance ₹50,000.

If you change the database passwords later, run `docker compose down -v` first. It deletes the data and the receipts.

## Demo: one claim from draft to paid

1. Divya: New claim, two lines above ₹25,000 in total. Attach bill on each line (a photo, a screenshot or a PDF),
   Save, Submit.
2. Arjun: Team approvals, Approve. It goes to finance.
3. Lakshmi: Finance approvals, open the claim, View bill to see each photo or PDF, Approve. The Engineering budget goes down.
4. Lakshmi: Payments, Mark paid.

Divya's page and bell change at every step without a reload. The claim page shows the history of every step.

Extras from the workshop topics: claim history, title search (pg_trgm), row-level security in PostgreSQL, and a PWA
(on a phone, open the site and use "Add to Home screen"; the service worker only runs in the production build, so
use Docker or `npm run build`, not `npm start`).

## Files in working order

The order they were built in, which is also the order a claim goes through them. Read top to bottom.

| # | Where | What it does | Day |
|---|---|---|---|
| 1 | `docs/SPEC.md` | the rules in words | 1 |
| 2 | `backend/claimdesk/domain/models.py` | claim, line, receipt, employee; the Money type; the ₹25,000 limit | 1 |
| 3 | `domain/policies.py`, `domain/workflow.py` | limit for each category; which status can go where | 1 |
| 4 | `domain/receipts.py`, `domain/exceptions.py`, `domain/audit.py` | bill checks, our errors, the action log | 1 |
| 5 | `domain/service.py` | every action on a claim, all the rules in one place | 1 |
| 6 | `domain/repository.py`, `domain/notifications.py`, `demo.py` | storage interface and in-memory store, who to tell, the Day 1 demo | 1 |
| 7 | `docs/API_SPEC.md` | the API in words | 2 |
| 8 | `backend/claimdesk/api/main.py`, `settings.py` | builds the app from the settings | 2 |
| 9 | `api/middleware.py`, `api/deps.py`, `api/security.py` | request log; token to signed-in user to service; passwords and JWT | 2 |
| 10 | `api/routes/` (`auth`, `claims`, `budgets`, `notifications`) | the endpoints (`/health` is in `main.py`) | 2 |
| 11 | `api/schemas.py`, `api/errors.py`, `api/files.py` | JSON in and out, one error shape, bills on disk | 2 |
| 12 | `api/stream.py` | the live bell (SSE) | 2 |
| 13 | `docs/SCHEMA.md` | the tables in words | 3 |
| 14 | `backend/migrations/versions/0001`, `0002` | tables and rules, then indexes | 3 |
| 15 | `backend/claimdesk/db/models.py`, `db/repository.py`, `db/cursors.py` | tables in Python; every query and the budget lock; page cursors | 3 |
| 16 | `db/outbox.py`, `db/listener.py` | send notifications; hear new ones and pass them to the stream | 3 |
| 17 | `people.py`, `seed.py` | demo people, budgets and logins | 3 |
| 18 | `docs/PERF.md`, `backend/perf.py` | query plans on 200,000 claims | 3 |
| 19 | `docs/UI_SPEC.md` | the screens in words | 4 |
| 20 | `frontend/src/app/app.routes.ts`, `app.ts`, `app.html` | pages, guards and the menu | 4 |
| 21 | `app/core/`, `app/shared/` | login, token, types, money, small shared parts | 4 |
| 22 | `app/features/login/`, `app/features/claims/` | login; my claims, claim form with bills, claim page | 4 |
| 23 | `app/features/approvals/`, `app/features/payments/` | team and finance queues; payments and budgets | 4 |
| 24 | `app/features/notifications/` | the bell and the live stream | 4 |
| 25 | `docker-compose.yml`, both `Dockerfile`s, `frontend/nginx.conf` | run everything with one command | 2, 4 |
| 26 | `migrations/versions/0003`, `0004`, `0005`, `ngsw-config.json`, `race.py` | history, title search, row-level security, PWA, race demo | extras |
| 27 | `docs/AI_NOTES.md` | where AI helped and what we checked | all |

Tests: `backend/tests/` (domain, `api/`, `db/`), the `*.spec.ts` files next to the code they test, and
`frontend/e2e/`.

## Backend

Python 3.12 or newer, from the `backend` folder:

```
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

| Command | What it does |
|---|---|
| `python -m claimdesk.demo` | Day 1 demo, no database |
| `python -m pytest` | all tests; needs `docker compose up -d db` |
| `ruff check .` and `ruff format --check .` | lint and formatting |
| `alembic upgrade head` | update the database |
| `uvicorn claimdesk.api.main:create_app --factory --reload --no-access-log` | run the API without Docker |
| `python perf.py` | measure the queries in docs/PERF.md |
| `python race.py` | race demo: 20 approvals at the same moment, with and without the budget lock |

The tests make their own database, `claimdesk_test`. Load `.env` first (`set -a && . ../.env && set +a`).

## Frontend

Node 22.22, 24.15 or 26 and newer, from the `frontend` folder:

```
npm install
npm start                          # http://localhost:4200, needs the API on port 8000
```

| Command | What it does |
|---|---|
| `npm test` | unit tests (Vitest) |
| `npm run lint` and `npm run format:check` | ESLint and Prettier |
| `npm run build` | production build |
| `npx playwright install chromium` | once, before the first E2E run |
| `npm run e2e` | E2E tests; needs `docker compose up` |

Each run of the full E2E flow uses ₹25,100.50 of Engineering's budget for this month, so it works about 7 times a
month. For fresh data: `docker compose down -v`, then up again.

## Git workflow

Protect `main` on GitHub. Work on a feature branch, push it, open a pull request, and a teammate reviews and
merges it.
