# Apparel Management System with CatVTON try-on and color recommendations

BS Computer Science thesis project. A store for ready-made and made-to-order clothing with a client portal and an admin portal.

| Folder | Purpose |
| --- | --- |
| `supabase/migrations` | The database: tables, constraints, triggers, Row Level Security, storage buckets |
| `backend` | Django REST API. The only writer to the database |
| `frontend` | Next.js client and admin portals |
| `inference` | CatVTON GPU service |
| `infra/local` | The real Supabase services in Docker, for local work |
| `docs` | Setup, deployment, API, algorithm and testing guides |

## Run it locally

Needs Docker, Python 3.13, Node 22 and `psql`.

```bash
./infra/local/up.sh                          # Supabase database, auth, storage, mail catcher

cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp .env.example .env                         # fill in the password and SERVICE_KEY from infra/local/.env
.venv/bin/python manage.py runserver

cd frontend && npm install
cp .env.example .env.local                   # fill in ANON_KEY from infra/local/.env
npm run dev
```

Open http://localhost:3000. Emails arrive at http://127.0.0.1:54324. API docs are at http://127.0.0.1:8000/api/docs.

Register an account, confirm it from the email, then make it the first administrator:

```bash
cd backend && .venv/bin/python manage.py make_admin you@example.com
```

## Test

```bash
cd backend && .venv/bin/pytest               # real PostgreSQL, real RLS
cd frontend && npm run typecheck && npm run lint && npx playwright test
```
