# Local setup

Everything runs on one computer: the real Supabase services in Docker, the Django API and the Next.js site. Virtual try-on also needs an NVIDIA GPU or a deployed GPU service (see [deployment.md](deployment.md)). Without one, the site says that try-on is unavailable. It never shows a fake result.

## You need

Docker, Python 3.12 or newer, Node 22 or newer, and the `psql` program. On Linux, MediaPipe also needs `libegl1 libgles2 libgl1 libglib2.0-0`. On Windows, use WSL 2.

## Steps

1. **Database, auth, storage and test mailbox.** This creates `infra/local/.env` with random local passwords and applies the migrations.

   ```bash
   ./infra/local/up.sh
   ```

2. **API**, on http://127.0.0.1:8000

   ```bash
   cd backend
   python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
   cp .env.example .env     # DATABASE_URL: POSTGRES_PASSWORD from infra/local/.env; SUPABASE_SECRET_KEY: SERVICE_KEY from there
   .venv/bin/python manage.py runserver
   ```

3. **Site**, on http://localhost:3000

   ```bash
   cd frontend
   npm install
   cp .env.example .env.local   # NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: ANON_KEY from infra/local/.env
   npm run dev
   ```

4. **First administrator.** Register on the site, open the confirmation email at http://127.0.0.1:54324, then:

   ```bash
   cd backend
   .venv/bin/python manage.py make_admin you@example.com
   .venv/bin/python manage.py seed_demo      # optional demo products and stock, only into an empty catalog
   ```

   Sign in at http://localhost:3000/admin/login. Invite other staff under **Staff**; they set their own password from the email.

The demo garment pictures are drawings. For meaningful try-on results, replace them with real photos of a garment on a plain background.

## Common problems

| What you see | Cause |
| --- | --- |
| "Set the … environment variable" | A value is missing in `backend/.env` |
| The browser reports a CORS error | The site's address is not in `CORS_ALLOWED_ORIGINS`. `localhost` and `127.0.0.1` count as different addresses |
| Every request answers 401 | `SUPABASE_URL` differs between the API and the site |
| `libGL.so.1` or `libEGL.so.1` not found | Install the graphics packages listed above |
| Try-on says it is unavailable | `TRYON_API_URL` and `TRYON_API_TOKEN` are not set |
