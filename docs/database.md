# Database, access rules and storage

The SQL files in `supabase/migrations` are the only source of the schema. Django's models describe the same tables but never change them (`managed = False`).

| File | Contents |
| --- | --- |
| `…01_schema.sql` | Tables, keys, checks, indexes |
| `…02_integrity.sql` | Triggers: sign-up, stock, order history, transactions, records that can't be edited |
| `…03_roles_and_settings.sql` | Roles, permissions, default settings |
| `…04_rls.sql` | Row Level Security |
| `…05_storage.sql` | Storage buckets and their policies |
| `…06_ai.sql` | Daily try-on count, stored styling advice |

To change the schema, add a new numbered file and run `infra/local/migrate.sh`. Never edit a file that was already applied.

## Tables

| Area | Tables |
| --- | --- |
| People and access | `profiles` (one per `auth.users` row), `roles`, `permissions`, `role_permissions`, `customers`, `customer_preferences`, `consent_records` |
| Catalog | `product_categories`, `products`, `product_colors`, `product_sizes`, `product_variants`, `product_images` |
| Stock | `inventory` (current quantity), `inventory_movements` (every change) |
| Orders | `orders`, `order_items`, `order_status_history`, `custom_requests`, `custom_request_images` |
| Production | `production_jobs`, `production_assignments`, `production_updates` |
| Money | `transactions`, `transaction_adjustments` |
| Try-on | `tryon_sessions`, `tryon_images`, `tryon_results`, `tryon_usage` |
| Colors | `skin_tone_analyses`, `color_recommendations`, `saved_color_palettes` |
| System | `generated_reports`, `audit_logs`, `system_settings` |

```mermaid
erDiagram
  roles ||--o{ profiles : has
  profiles ||--o| customers : "is a"
  customers ||--o{ orders : places
  orders ||--|{ order_items : contains
  orders ||--o{ order_status_history : records
  orders ||--o| production_jobs : needs
  orders ||--o{ transactions : "is paid by"
  transactions ||--o{ transaction_adjustments : "is corrected by"
  production_jobs ||--o{ production_assignments : "is given to"
  production_jobs ||--o{ production_updates : logs
  customers ||--o{ custom_requests : sends
  custom_requests |o--o| orders : becomes
  product_categories ||--o{ products : groups
  products ||--o{ product_variants : "comes in"
  products ||--o{ product_images : shows
  product_variants ||--o| inventory : stocks
  product_variants ||--o{ inventory_movements : moves
  product_variants ||--o{ order_items : "is sold as"
  customers ||--o{ tryon_sessions : starts
  tryon_sessions ||--o{ tryon_images : uses
  tryon_sessions ||--o| tryon_results : gives
  customers ||--o{ skin_tone_analyses : requests
  skin_tone_analyses ||--o{ color_recommendations : gives
  customers ||--o{ saved_color_palettes : keeps
```

An order item keeps a copy of the product's name, color, size, price and cost at the time of ordering, so later catalog edits never change old orders or reports.

## Rules the database enforces itself

- Stock changes only through `inventory_movements`, and never goes below zero.
- Stock movements, transaction adjustments and audit logs can't be edited or deleted. Transactions can't be deleted.
- A transaction's amount changes only through an adjustment with a reason. Payment status is calculated from the transactions.
- Each order status change is written to the history. Orders are never completed automatically: only an authorized status change does it.
- A new account always starts as a customer, whatever the browser sends.

## Who can reach what

There are two ways to the data, and each is closed on its own.

**Django API.** It connects as the database owner, is the only writer, and checks a permission on every endpoint. A test calls every endpoint as a visitor, as a customer and as staff.

**Supabase Data API.** Anyone who holds the public key can call it, so Row Level Security limits it: visitors read the published catalog, customers read their own rows, and staff read what their permissions allow. Cost prices are not readable. Almost nothing is writable. Staff, including administrators, can't read try-on photos, results or skin-tone analyses.

| Role | Permissions at the start (an administrator can change them) |
| --- | --- |
| Administrator | Everything |
| Manager | Everything except staff accounts, audit logs and settings |
| Inventory staff | Dashboard, products, stock |
| Production staff | Dashboard, and the production jobs assigned to them |
| Customer | Their own account, orders, photos and results |

## Storage

| Bucket | Access | Contents |
| --- | --- | --- |
| `product-images` | Public | Catalog photos |
| `customer-uploads` | Private | Try-on photos, `<customer id>/…` |
| `virtual-tryon-results` | Private | Generated previews, `<customer id>/…` |
| `custom-request-references` | Private | Reference photos for custom requests |
| `profile-images` | Private | Profile pictures |

Browsers never upload to storage directly. Django checks the real file type, size and dimensions, fixes the rotation, removes metadata such as the location, and saves a fresh copy. Private files are opened only through links that expire. Unsaved try-ons are deleted after `tryon_retention_days` (30). Face photos for the skin-tone analysis are never stored.
