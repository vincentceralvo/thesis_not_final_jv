# Testing

```bash
cd backend   && .venv/bin/pytest                      # API, database, RLS, algorithms, reports, security
cd frontend  && npm run typecheck && npm run lint && npm test
cd inference && python -m pip install -r tests/requirements.txt && python -m pytest
```

The backend tests use the real local PostgreSQL with the real migrations and policies, and roll back each test. The browser tests need the whole local stack plus a stand-in for the GPU:

```bash
# 1. stand-in image service: returns a picture that says the model was not used
cd inference && INFERENCE_TOKEN=<any 32+ characters> python -m uvicorn tests.stand_in_server:app --port 8099
# 2. API pointed at it
cd backend && TRYON_API_URL=http://127.0.0.1:8099 TRYON_API_TOKEN=<the same> THROTTLE_AI=100/min .venv/bin/python manage.py runserver
# 3. site and tests
cd frontend && npm run build && npm start
cd frontend && npx playwright install chromium && npm run e2e
```

The stand-in is only for tests. Nothing in the site or API starts it.

## What is covered

| Requirement | Where |
| --- | --- |
| Registration, sign-in, roles, consent, staff invitations | `backend/tests/test_accounts.py`, `e2e/accounts.spec.ts` |
| Products, stock, orders, custom requests, production, transactions | `backend/tests/test_business.py`, `e2e/business.spec.ts` |
| Try-on: checks, queue, progress, failure, limits, privacy, deletion | `backend/tests/test_tryon.py`, `inference/tests/test_service.py`, `e2e/ai.spec.ts` |
| Skin tone and colors: color math, light changes, photo refusals, matching | `backend/tests/test_colors.py`, `e2e/ai.spec.ts` |
| Reports: totals, filters, day limits, CSV and PDF | `backend/tests/test_reports.py`, `e2e/reports.spec.ts` |
| Every endpoint by role, private files, RLS, error output, number of queries | `backend/tests/test_security.py` and the files above |
| The whole path: colors, try-on, order, production, pickup, payment, report | `e2e/journey.spec.ts` |
| Phone and tablet widths, form errors | `e2e/accounts.spec.ts`, `e2e/business.spec.ts` |

## The real CatVTON model

The tests above say nothing about image quality. Run the real model on a GPU as described in [deployment.md](deployment.md#2-catvton-on-a-gpu) and record for the thesis:

| Case | Garment | Pose and background | Seconds | GPU memory | Garment kept (1 to 5) | Person kept (1 to 5) | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | T-shirt, plain | Front, plain wall | | | | | |
| 2 | Shirt, patterned | Front, room | | | | | |
| 3 | Trousers | Front, full body | | | | | |
| 4 | Dress | Front, full body | | | | | |
| 5 | Long sleeves | Arms crossed | | | | | |

Use photos of people who agreed to it, with varied builds and skin tones. For number-based results, CatVTON's authors report SSIM, LPIPS, FID and KID on the VITON-HD and DressCode datasets.
