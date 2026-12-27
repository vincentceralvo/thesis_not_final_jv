# Web-Based Apparel Management System with CatVTON-Powered Virtual Try-On and AI-Based Skin-Tone Color Recommendations

A BS Computer Science thesis project. Customers browse ready-made clothing or ask for made-to-order pieces, see a garment on their own photo, and find colors that suit their skin tone. Staff run the catalog, stock, orders, production, payments taken in person and reports.

## What it does

**Client portal:** accounts with email confirmation, catalog with filters, bag and orders, custom requests with quotes, order and production tracking, purchase history, virtual try-on by upload or camera with before-and-after view, history and download, skin-tone analysis with matching products, saved palettes, photo consent and deletion.

**Admin portal:** a dashboard by role, products and variants, stock with a full movement history, orders, custom requests, production jobs, transactions with corrections, customers, eight reports with CSV and PDF export, staff and permissions, audit log and settings.

It has no online payment, delivery or payroll, on purpose.

## How it fits together

```mermaid
flowchart LR
  B[Browser] --> F[Next.js site<br/>Vercel]
  B -- sign-in --> A[Supabase Auth]
  B -- access token --> D[Django REST API<br/>Render]
  D --> P[(Supabase PostgreSQL)]
  D --> S[(Supabase Storage)]
  D -- private token --> C[CatVTON service<br/>GPU]
  D -. optional text .-> O[OpenAI API]
```

Django is the center: it is the only writer to the database and the only part that holds secrets. The site holds public values only. Try-on jobs run in the background on the GPU service while the page shows their progress.

## Status

| Part | State |
| --- | --- |
| Client and admin portals, API, database, reports | Working and tested on a local Supabase |
| Skin-tone analysis and color recommendations | Working and tested. The undertone limits are not yet validated with people |
| CatVTON integration | Written against the official code and tested around the model. **The model itself has not been run yet**, because it needs a GPU. [How to check it](docs/deployment.md#2-catvton-on-a-gpu) |
| Written styling advice (OpenAI) | Written and tested with recorded answers. Not yet run with a real key |
| Live deployment | Files and steps are ready. Not deployed yet |

## Guides

| Guide | For |
| --- | --- |
| [Local setup](docs/setup.md) | Running everything on one computer |
| [Deployment](docs/deployment.md) | Supabase, the CatVTON GPU, Render, Vercel, every environment variable |
| [Database, access rules and storage](docs/database.md) | Tables, triggers, Row Level Security, buckets |
| [API](docs/api.md) | Every endpoint and who may use it |
| [Algorithms and AI](docs/algorithms.md) | CatVTON, skin tone, color scoring, and their limits |
| [Testing](docs/testing.md) | How to run the tests and what they cover |

## Folders

```
backend/                    Django REST API
  config/                   Settings, routes, server entry point
  common/                   Answer format, permission check, rate limits, image checks, storage, audit log, commands
  accounts/                 Sign-in check, profile, staff, roles, consent, settings
  customers/                Customer records and consent
  products/                 Catalog, variants, colors, sizes, product photos
  inventory/                Stock and stock movements
  orders/                   Orders, status changes, custom requests
  production/               Production jobs, assignments, progress
  transactions/             Payments, refunds, corrections, purchase history
  virtual_tryon/            Try-on sessions, link to the CatVTON service, retention
  color_recommendations/    Skin-tone analysis, palette scoring, optional OpenAI text
  reports/                  Dashboard figures, reports, CSV and PDF
  tests/                    API, database and algorithm tests
  Dockerfile                Image that Render runs
frontend/                   Next.js site
  src/app/(store)/          Client pages
  src/app/(auth)/           Sign-in, registration, password reset
  src/app/admin/            Admin pages
  src/components/           Interface parts, by area; ui.tsx holds the shared ones
  src/lib/                  API client, sign-in client, formats, checks, types
  src/proxy.ts              Sends signed-out visitors to sign-in and refreshes the session
  e2e/                      Browser tests
inference/                  CatVTON GPU service
  catvton_service/          Model wrapper, job queue, HTTP API
  gpu_server.py             Start on your own GPU machine
  modal_app.py              Start on Modal
  tests/                    Service tests, and check_model.py for the real model
supabase/migrations/        The database, as SQL
infra/local/                Supabase in Docker for local work
docs/                       Guides
render.yaml                 Render settings for the API
```

## Start

```bash
./infra/local/up.sh
```

Then follow [local setup](docs/setup.md) for the API, the site and the first administrator.

## Privacy and security

- Every endpoint declares who may use it, and one that declares nothing is refused. Row Level Security protects the database a second time.
- Try-on photos and results are private, open only through links that expire, and can be deleted at any time. Staff can't see them. Staff who handle orders can see reference photos that a customer attaches to a custom request. Face photos for the color analysis are never stored.
- A photo is refused until its owner gives consent.
- Passwords are handled by Supabase Auth and never reach the API or its tables. Secrets come from environment variables.

## Limits and licenses

- A try-on is a generated preview. It does not show actual size, fit, fabric behavior or exact color.
- Color recommendations are styling suggestions, not a medical or racial classification.
- **CatVTON is licensed CC BY-NC-SA 4.0, for non-commercial use.** It fits a thesis. A shop that sells with it needs the authors' permission.
- The demo garment pictures are drawings. Use real photos for meaningful try-on results.
