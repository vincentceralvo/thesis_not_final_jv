# Deployment

| Part | Where | Why there |
| --- | --- | --- |
| Database, sign-in, photo storage | Supabase | Required by the project |
| CatVTON | Modal, or your own NVIDIA machine | Render and Vercel have no GPUs |
| Django API | Render | Holds every secret and talks to all other parts |
| Site | Vercel | Holds only public values |

Do the steps in this order, because each one needs values from the one before. Keep secrets in the providers' dashboards, never in the repository.

## 1. Supabase

1. Create a project. Choose a region near your users (Singapore for the Philippines) and save the database password.
2. Copy the **Session pooler** connection string from **Connect**. It works over IPv4, which Render needs. Add `?sslmode=require` at the end.
3. Apply the migrations. They create the tables, triggers, Row Level Security, roles, settings and storage buckets, and each runs once.

   ```bash
   DATABASE_URL='postgresql://postgres.<ref>:<password>@<pooler-host>:5432/postgres?sslmode=require' ./infra/local/migrate.sh
   ```

   `npx supabase link` followed by `npx supabase db push` does the same.
4. Under **Project Settings > API Keys**, copy the **publishable** key (for the site) and the **secret** key (for the API only). Under **JWT Keys**, check that the project signs with an asymmetric key (ES256 or RS256). The API verifies tokens with the public key and does not accept the old shared secret.
5. Under **Authentication > Providers > Email**, keep "Confirm email" on and set the minimum password length to 8 or more.
6. **Set up your own SMTP provider** under **Authentication > Emails > SMTP Settings**. Supabase's built-in sender only delivers to members of your Supabase team, two messages an hour, so customers would never receive their confirmation email.
7. After step 4 (Vercel), set **Authentication > URL Configuration**: Site URL to the site's address, and add `https://<your-site>/auth/callback**` to the redirect URLs.

Optional: with your own SMTP you can edit the email templates. If a link should also work in a different browser from the one the person started in, use this address in the template, with `type=email` for confirmation, `type=recovery&next=/reset-password` for password reset and `type=invite&next=/reset-password` for invitations:

```
{{ .SiteURL }}/auth/callback?token_hash={{ .TokenHash }}&type=email
```

Buckets created by the migrations: `product-images` is public. `customer-uploads`, `virtual-tryon-results`, `custom-request-references` and `profile-images` are private and are only opened through links that expire. Free Supabase projects can be paused when nobody uses them, so open the project before a demo.

## 2. CatVTON on a GPU

**License first.** CatVTON's code and weights are CC BY-NC-SA 4.0: a thesis is fine, a real shop is not. Selling with it needs written permission from its authors.

**The model has not been run by this repository's tests**, because they ran without a GPU and without access to its weights. Do the check in step 4 below before you rely on it.

### Modal (recommended: billed per second, off when idle)

```bash
cd inference
python3 -m venv .venv && .venv/bin/pip install modal && . .venv/bin/activate      # Python 3.11 or newer
modal setup                                                                      # 1. sign in
modal secret create catvton INFERENCE_TOKEN=<token>                              # 2. <token> comes from: openssl rand -hex 32
modal run modal_app.py::download_weights                                         # 3. several GB, once
modal run modal_app.py --person me.jpg --garment shirt.jpg --cloth-type upper    # 4. the real model; look at result.png
modal deploy modal_app.py                                                        # 5. prints the address ending in modal.run
```

Keep the token in a password manager, because Render needs the same value. `cloth-type` is `upper`, `lower` or `overall`.

One GPU container runs at most and stops two minutes after the last job, so the first try-on after a pause also waits for the model to load. When this was written, a T4 cost about $0.60 an hour and Modal's free plan included $30 of credit a month. Set a spending limit in Modal.

### Your own machine

Needs Linux, an NVIDIA card with 8 GB or more, and the NVIDIA Container Toolkit.

```bash
cd inference
docker build -t catvton .
docker run --rm --gpus all -v catvton-weights:/weights catvton /opt/py39/bin/python -m catvton_service.download
docker run --rm --gpus all -v catvton-weights:/weights -v "$PWD/photos:/photos" catvton \
  /opt/py39/bin/python tests/check_model.py /photos/me.jpg /photos/shirt.jpg upper --out /photos/result.png
docker run -d --restart unless-stopped --gpus all -p 127.0.0.1:8080:8080 -v catvton-weights:/weights \
  -e INFERENCE_TOKEN=<token> -e CATVTON_PRECISION=bf16 catvton
```

Use `fp16` instead of `bf16` on cards older than the RTX 30 series. Put HTTPS in front before the API on Render uses it, for example with a Cloudflare Tunnel, because customers' photos travel over this connection.

### What to check

- The garment in `result.png` has the right color, pattern and sleeve length, and the face is unchanged.
- Repeat for `lower` and `overall`, and for people of different builds and skin tones. Note the time and GPU memory for the thesis.
- `curl https://<address>/health` answers `ok`, and `curl https://<address>/v1/jobs/x` answers 401.

## 3. Django API on Render

1. **New > Blueprint**, and choose this repository. Render reads [`render.yaml`](../render.yaml) and asks for the values below.
2. Leave `FRONTEND_URL` and `CORS_ALLOWED_ORIGINS` as `https://example.com` for now. Correct them after the Vercel step.
3. Check `https://<api>.onrender.com/api/v1/health` and `/api/docs`.

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | Session pooler string from Supabase, with `?sslmode=require` |
| `SUPABASE_URL` | `https://<ref>.supabase.co` |
| `SUPABASE_SECRET_KEY` | Supabase secret key. **Secret** |
| `FRONTEND_URL`, `CORS_ALLOWED_ORIGINS` | The site's address, `https://…`, no slash at the end |
| `TRYON_API_URL`, `TRYON_API_TOKEN` | The CatVTON address and its `INFERENCE_TOKEN`. **Secret** |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Optional written styling advice, for example `gpt-6-luna`. Both or neither. **Secret** |
| `DJANGO_SECRET_KEY` | Render generates it |
| `NUM_PROXIES` | Hops in front of the API, 3 on Render when this was written. After the first deployment, sign in, change a setting, and check that **Audit logs** shows your own IP address. If not, change this number |
| `BUSINESS_TIME_ZONE` | Decides where a day starts in reports. Same as the site's value |

Other optional variables, with their defaults: `TRYON_TIMEOUT_SECONDS` 900, `TRYON_STEPS` 50, `TRYON_GUIDANCE` 2.5, `THROTTLE_ANON` 120/min, `THROTTLE_USER` 300/min, `THROTTLE_UPLOAD` 30/min, `THROTTLE_AI` 10/min, `THROTTLE_EXPORT` 20/min, `REDIS_URL` (needed before you run more than one process), `LOG_LEVEL`.

The free plan sleeps after 15 minutes and takes about a minute to wake. Use a paid plan for a demo or defense.

**First administrator.** Free Render services have no shell, so run this on your computer with the production values in `backend/.env`, then put your local values back:

```bash
cd backend && .venv/bin/python manage.py make_admin you@example.com
```

**Clean-up of expired photos** happens after each try-on. To run it on a schedule too, run `manage.py sync_tryons` daily, for example as a paid Render cron job with the same image and variables.

## 4. Site on Vercel

1. Import the repository and set **Root Directory** to `frontend`. Vercel recognizes Next.js.
2. Set these variables before the first build. They are public and are built into the site, so redeploy after a change.

| Variable | Value |
| --- | --- |
| `NEXT_PUBLIC_SUPABASE_URL` | `https://<ref>.supabase.co` |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | The publishable key. Never the secret key |
| `NEXT_PUBLIC_API_URL` | `https://<api>.onrender.com` |
| `NEXT_PUBLIC_BUSINESS_TIME_ZONE` | `Asia/Manila` |

3. Go back and enter the site's address in Render (`FRONTEND_URL`, `CORS_ALLOWED_ORIGINS`) and Supabase (URL configuration).

## 5. Check the live system

1. Register with an address outside your team, and confirm it from the email.
2. Analyze a face photo, start a try-on, and wait for the result.
3. Order something, then confirm it, record the payment and complete it as a manager.
4. Open `/admin` as a customer. You should be sent away.
5. In Supabase, open a file in `customer-uploads` by its public address. It must be refused.
6. Run **Database > Advisors** in Supabase and read any security warning.

Before real customers use it: set the store's name, address and contact email under **Settings**, have the privacy text at `/privacy` reviewed against the Data Privacy Act of 2012, and set up database backups (free Supabase projects have none).

## Known dependency notice

`pip-audit` reports CVE-2026-137940 for Pillow 13.0.0, a crash in `ImageMath` with crafted TIFF files. No fixed version was out when this was written. This app accepts only JPEG, PNG and WebP and does not use `ImageMath`. Update Pillow when a fix is released.
