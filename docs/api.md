# API

Base address: `https://<api>/api/v1`. Interactive documentation with every field is at `/api/docs`, and the OpenAPI file is at `/api/schema`.

## Signing in

The browser signs in with Supabase Auth and sends the access token with each request:

```
Authorization: Bearer <access token>
```

The API checks the token's signature, issuer, audience and expiry, then reads the role and permissions from the database, so a change takes effect at once and a disabled account is refused.

## Answers

```json
{ "success": true, "data": { }, "meta": { "page": 1, "page_size": 20, "total": 42, "pages": 3 } }
{ "success": false, "error": { "code": "insufficient_stock", "message": "Only 2 left.", "details": { } } }
```

Lists take `page` and `page_size` (100 at most) and have `meta`. Amounts are text such as `"1300.00"`, so no cents are lost. Times are ISO 8601.

| Status | Meaning |
| --- | --- |
| 400 | A field is wrong; `details` names it |
| 401 | Not signed in, or the token expired |
| 403 | Signed in without the needed permission, or `consent_required` before a photo is accepted |
| 404 | Doesn't exist, or belongs to someone else |
| 409 | Not possible now, for example `insufficient_stock`, `invalid_transition` |
| 429 | Too many requests (`Retry-After` says how long to wait), or `daily_limit` for try-ons |
| 503 | A service isn't reachable or set up: `service_unavailable`, `storage_unavailable`, `advice_unavailable` |

## Endpoints

"customer" and "user" mean a signed-in person who sees only their own data. A name such as `orders.view` is a permission.

### Store and account

| Request | Access | What it does |
| --- | --- | --- |
| `GET /health` | public | API and database respond |
| `GET /me` | user | Profile, role and permissions |
| `PATCH /me` | user | Change name, phone, address |
| `POST /me/avatar` | user | Upload a profile picture (`image`) |
| `DELETE /me/avatar` | user | Remove it |
| `GET /me/consents` | customer | Photo consents |
| `POST /me/consents` | customer | Give consent for a purpose |
| `DELETE /me/consents/{purpose}` | customer | Withdraw consent |
| `GET /store` | public | Store name, currency, address, contact |

### Catalog

| Request | Access | What it does |
| --- | --- | --- |
| `GET /catalog/filters` | public | Values that have products |
| `GET /catalog/products` | public | Published products. Filters: `search`, `category`, `type`, `colors`, `sizes`, `min_price`, `max_price`, `featured`, `tryon`, `sort` |
| `GET /catalog/products/{slug}` | public | One product with variants and photos |

### Orders, custom requests and purchases

| Request | Access | What it does |
| --- | --- | --- |
| `GET /custom-requests` | customer | Own custom requests |
| `POST /custom-requests` | customer | Send one: `title`, `description`, `quantity`, `measurements` in cm, `budget` |
| `GET /custom-requests/{id}` | customer | One request |
| `POST /custom-requests/{id}/accept` | customer | Accept the quote, which creates the order |
| `POST /custom-requests/{id}/cancel` | customer | Withdraw the request |
| `POST /custom-requests/{id}/images` | customer | Add a reference photo |
| `GET /orders` | customer | Own orders |
| `POST /orders` | customer | Place an order: `items: [{variant_id, quantity}]`, `customer_note`, `idempotency_key` |
| `GET /orders/{id}` | customer | One order with its status history and production updates |
| `POST /orders/{id}/cancel` | customer | Cancel before confirmation: `reason` |
| `GET /purchases` | customer | Own payments and refunds |

### Virtual try-on

| Request | Access | What it does |
| --- | --- | --- |
| `GET /tryon` | customer | Own try-on history |
| `POST /tryon` | customer | Start: multipart `product_id`, `color_id`, `photo` or `previous_id`. Answers 202 |
| `DELETE /tryon` | customer | Delete all own try-ons with their files |
| `GET /tryon/status` | customer | Whether try-on is available, and how many are left today |
| `GET /tryon/{id}` | customer | Status and progress. Poll until `completed` or `failed` |
| `DELETE /tryon/{id}` | customer | Delete it with its files |
| `GET /tryon/{id}/download` | customer | Download the result |
| `POST /tryon/{id}/retry` | customer | Run a failed one again |
| `POST /tryon/{id}/save` | customer | Keep the result, or let it expire |

### Skin tone and colors

| Request | Access | What it does |
| --- | --- | --- |
| `GET /palettes` | customer | Saved palettes |
| `POST /palettes` | customer | Save a palette |
| `DELETE /palettes/{id}` | customer | Delete a palette |
| `GET /skin-tone` | customer | Own analyses |
| `POST /skin-tone` | customer | Analyze a face photo: multipart `photo`. The photo is not stored |
| `GET /skin-tone/{id}` | customer | One analysis with recommended colors |
| `PATCH /skin-tone/{id}` | customer | Save it, or correct the undertone |
| `DELETE /skin-tone/{id}` | customer | Delete it |
| `POST /skin-tone/{id}/advice` | customer | Written styling advice, if OpenAI is set up |
| `GET /skin-tone/{id}/catalog-colors` | customer | Catalog colors that match |
| `GET /skin-tone/{id}/products` | customer | Products in matching colors |

### Admin

| Request | Access | What it does |
| --- | --- | --- |
| `GET /admin/audit-logs` | `audit.view` | Audit log |
| `GET /admin/categories` | `products.view` | List categories |
| `POST /admin/categories` | `products.manage` | Add one |
| `GET /admin/categories/{id}` | `products.view` | One of them |
| `PATCH /admin/categories/{id}` | `products.manage` | Edit it |
| `DELETE /admin/categories/{id}` | `products.manage` | Delete it, if nothing uses it |
| `GET /admin/colors` | `products.view` | List colors |
| `POST /admin/colors` | `products.manage` | Add one |
| `GET /admin/colors/{id}` | `products.view` | One of them |
| `PATCH /admin/colors/{id}` | `products.manage` | Edit it |
| `DELETE /admin/colors/{id}` | `products.manage` | Delete it, if nothing uses it |
| `GET /admin/custom-requests` | `orders.view` | All custom requests |
| `GET /admin/custom-requests/{id}` | `orders.view` | One request |
| `POST /admin/custom-requests/{id}/review` | `orders.manage` | `action` under_review, quoted or rejected, `quoted_price`, `staff_response` |
| `GET /admin/customers` | `customers.view` | Customers |
| `GET /admin/customers/{id}` | `customers.view` | One customer with order history |
| `GET /admin/dashboard` | `dashboard.view` | Totals, charts and recent records, by permission |
| `GET /admin/inventory` | `inventory.view` | Stock per variant |
| `GET /admin/inventory-movements` | `inventory.view` | Stock history |
| `POST /admin/inventory-movements` | `inventory.manage` | Stock in, stock out or counted quantity: `variant_id`, `movement_type`, `quantity`, `reason` |
| `PATCH /admin/inventory/{id}` | `inventory.manage` | Low-stock threshold |
| `GET /admin/orders` | `orders.view` | All orders. Filters: `search`, `status`, `payment_status`, `type`, `customer`, dates |
| `GET /admin/orders/{id}` | `orders.view` | One order |
| `POST /admin/orders/{id}/status` | `orders.manage` | Next status: `status`, `note`. Confirming takes stock, cancelling returns it |
| `GET /admin/permissions` | `staff.manage` | All permissions |
| `PATCH /admin/product-images/{id}` | `products.manage` | Change a photo's color, order or main photo |
| `DELETE /admin/product-images/{id}` | `products.manage` | Remove a photo |
| `GET /admin/production/jobs` | `production.view` | The queue. Production staff see only their own jobs |
| `GET /admin/production/jobs/{id}` | `production.view` | One job |
| `PATCH /admin/production/jobs/{id}` | `production.manage` | `due_date`, `staff_ids` |
| `POST /admin/production/jobs/{id}/updates` | `production.update` | `status`, `progress`, `note`, `visible_to_customer` |
| `GET /admin/production/staff` | `production.manage` | Staff who can be assigned |
| `GET /admin/products` | `products.view` | All products |
| `POST /admin/products` | `products.manage` | Add a product |
| `GET /admin/products/{id}` | `products.view` | One product |
| `PATCH /admin/products/{id}` | `products.manage` | Edit, publish or archive |
| `DELETE /admin/products/{id}` | `products.manage` | Archive it |
| `POST /admin/products/{id}/images` | `products.manage` | Add a photo |
| `POST /admin/products/{id}/variants` | `products.manage` | Add a color and size |
| `GET /admin/reports` | `reports.view` | Available reports with columns and filters |
| `GET /admin/reports/{key}` | `reports.view` | One report: summary, chart and rows |
| `GET /admin/reports/{key}/export.{format}` | `reports.view` | Download as `csv` or `pdf` |
| `GET /admin/roles` | `staff.manage` | Roles with permissions |
| `PATCH /admin/roles/{id}` | `staff.manage` | Change a role's permissions |
| `GET /admin/settings` | `settings.manage` | System settings |
| `PATCH /admin/settings/{key}` | `settings.manage` | Change a setting |
| `GET /admin/sizes` | `products.view` | List sizes |
| `POST /admin/sizes` | `products.manage` | Add one |
| `GET /admin/sizes/{id}` | `products.view` | One of them |
| `PATCH /admin/sizes/{id}` | `products.manage` | Edit it |
| `DELETE /admin/sizes/{id}` | `products.manage` | Delete it, if nothing uses it |
| `GET /admin/transactions` | `transactions.view` | All payments and refunds |
| `POST /admin/transactions` | `transactions.manage` | Record one taken in person: `order_id`, `transaction_type`, `amount`, `payment_method` |
| `GET /admin/transactions/{id}` | `transactions.view` | One transaction with its adjustments |
| `POST /admin/transactions/{id}/adjust` | `transactions.manage` | Correct an amount: `new_amount`, `reason` |
| `GET /admin/users` | `staff.manage` | Accounts |
| `POST /admin/users` | `staff.manage` | Invite staff: `email`, `full_name`, `role_id` |
| `GET /admin/users/{id}` | `staff.manage` | One account |
| `PATCH /admin/users/{id}` | `staff.manage` | Change role, or turn access on or off |
| `PATCH /admin/variants/{id}` | `products.manage` | Change price, SKU or active state |

Report keys: `sales`, `best-sellers`, `purchases`, `inventory`, `low-stock`, `order-status`, `production`, `transactions`.

## Image service (private)

Only Django calls this service in `inference/`, with `Authorization: Bearer <INFERENCE_TOKEN>`.

| Request | What it does |
| --- | --- |
| `POST /v1/jobs` | Multipart `person`, `garment`, `cloth_type` (upper, lower, overall), `seed`, `steps`, `guidance`. Answers 202 with the job's `id` |
| `GET /v1/jobs/{id}` | `status`, `stage`, `progress`, and `error`, or the size, model version and time |
| `GET /v1/jobs/{id}/result` | The PNG, once completed |
| `DELETE /v1/jobs/{id}` | Deletes the photos and the result |
| `GET /health` | No token needed |
