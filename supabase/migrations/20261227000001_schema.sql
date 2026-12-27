-- =====================================================================
-- Apparel Management System: tables, constraints, indexes
-- Runs on Supabase (needs the auth and storage schemas Supabase provides).
-- =====================================================================
create schema if not exists private;

-- ---------- helpers ----------
create or replace function private.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin new.updated_at := now(); return new; end $$;

create or replace function private.forbid_change() returns trigger
language plpgsql set search_path = '' as $$
begin
  raise exception '% is append-only', tg_table_name using errcode = 'integrity_constraint_violation';
end $$;

-- =============== AUTHENTICATION AND USERS ===============
create table public.roles (
  id          uuid primary key default gen_random_uuid(),
  key         text not null unique check (key ~ '^[a-z_]+$'),
  name        text not null,
  description text not null default '',
  is_staff    boolean not null default true,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create table public.permissions (
  key         text primary key check (key ~ '^[a-z_]+\.[a-z_]+$'),
  description text not null
);
create table public.role_permissions (
  id             uuid primary key default gen_random_uuid(),
  role_id        uuid not null references public.roles(id) on delete cascade,
  permission_key text not null references public.permissions(key) on delete cascade,
  created_at     timestamptz not null default now(),
  unique (role_id, permission_key)
);
create table public.profiles (
  id          uuid primary key references auth.users(id) on delete cascade,
  role_id     uuid not null references public.roles(id) on delete restrict,
  email       text not null,
  full_name   text not null default '' check (char_length(full_name) <= 120),
  phone       text not null default '' check (char_length(phone) <= 30),
  avatar_path text,
  is_active   boolean not null default true,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create unique index profiles_email_key on public.profiles (lower(email));
create index profiles_role_idx on public.profiles (role_id);

-- =============== CUSTOMER INFORMATION ===============
create table public.customers (
  id         uuid primary key default gen_random_uuid(),
  profile_id uuid not null unique references public.profiles(id) on delete cascade,
  address    text not null default '' check (char_length(address) <= 500),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create table public.customer_preferences (
  customer_id        uuid primary key references public.customers(id) on delete cascade,
  preferred_size_ids uuid[] not null default '{}',
  undertone_override text check (undertone_override in ('warm','cool','neutral')),
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
-- Proof of consent for photo processing. Withdrawn, never deleted.
create table public.consent_records (
  id             uuid primary key default gen_random_uuid(),
  customer_id    uuid not null references public.customers(id) on delete cascade,
  purpose        text not null check (purpose in ('virtual_tryon','skin_tone_analysis')),
  policy_version text not null,
  granted_at     timestamptz not null default now(),
  revoked_at     timestamptz,
  check (revoked_at is null or revoked_at >= granted_at)
);
create unique index consent_one_active on public.consent_records (customer_id, purpose) where revoked_at is null;

-- =============== APPAREL CATALOG ===============
create table public.product_categories (
  id          uuid primary key default gen_random_uuid(),
  name        text not null check (char_length(name) between 1 and 80),
  slug        text not null unique,
  description text not null default '',
  sort_order  integer not null default 0,
  is_active   boolean not null default true,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create unique index product_categories_name_key on public.product_categories (lower(name));
create table public.product_colors (
  id         uuid primary key default gen_random_uuid(),
  name       text not null check (char_length(name) between 1 and 60),
  hex        text not null check (hex ~ '^#[0-9A-F]{6}$'),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create unique index product_colors_name_key on public.product_colors (lower(name));
create table public.product_sizes (
  id         uuid primary key default gen_random_uuid(),
  name       text not null check (char_length(name) between 1 and 30),
  sort_order integer not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create unique index product_sizes_name_key on public.product_sizes (lower(name));
create table public.products (
  id              uuid primary key default gen_random_uuid(),
  category_id     uuid not null references public.product_categories(id) on delete restrict,
  name            text not null check (char_length(name) between 1 and 160),
  slug            text not null unique,
  description     text not null default '',
  product_type    text not null check (product_type in ('ready_made','made_to_order')),
  status          text not null default 'draft' check (status in ('draft','active','archived')),
  price           numeric(12,2) not null check (price >= 0),
  cost_price      numeric(12,2) check (cost_price >= 0),
  is_featured     boolean not null default false,
  tryon_type      text check (tryon_type in ('upper','lower','overall')),  -- CatVTON cloth_type; null = no try-on
  production_days integer check (production_days between 1 and 365),
  created_by      uuid references public.profiles(id) on delete set null,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);
create index products_status_created_idx on public.products (status, created_at desc);
create index products_category_idx on public.products (category_id);
create table public.product_variants (
  id         uuid primary key default gen_random_uuid(),
  product_id uuid not null references public.products(id) on delete cascade,
  color_id   uuid not null references public.product_colors(id) on delete restrict,
  size_id    uuid not null references public.product_sizes(id) on delete restrict,
  sku        text not null unique,
  is_active  boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (product_id, color_id, size_id)
);
create index product_variants_color_idx on public.product_variants (color_id);
create index product_variants_size_idx on public.product_variants (size_id);
create table public.product_images (
  id           uuid primary key default gen_random_uuid(),
  product_id   uuid not null references public.products(id) on delete cascade,
  color_id     uuid references public.product_colors(id) on delete set null,
  storage_path text not null unique,
  alt_text     text not null default '',
  is_primary   boolean not null default false,
  is_garment   boolean not null default false,  -- clean garment photo used as CatVTON input
  width        integer not null check (width > 0),
  height       integer not null check (height > 0),
  sort_order   integer not null default 0,
  created_at   timestamptz not null default now()
);
create index product_images_product_idx on public.product_images (product_id, sort_order);
create unique index product_images_one_primary on public.product_images (product_id) where is_primary;

-- =============== ORDERS ===============
create sequence public.order_number_seq;
create table public.orders (
  id                  uuid primary key default gen_random_uuid(),
  order_number        text not null unique
                      default 'ORD-' || to_char(now(),'YYYY') || '-' || lpad(nextval('public.order_number_seq')::text, 6, '0'),
  customer_id         uuid not null references public.customers(id) on delete restrict,
  order_type          text not null check (order_type in ('ready_made','made_to_order','custom')),
  status              text not null default 'pending' check (status in
                      ('pending','confirmed','in_production','quality_checking','ready_for_pickup','completed','cancelled')),
  payment_status      text not null default 'unpaid' check (payment_status in ('unpaid','partially_paid','paid','refunded')),
  total               numeric(12,2) not null default 0 check (total >= 0),
  customer_note       text not null default '' check (char_length(customer_note) <= 1000),
  cancellation_reason text,
  idempotency_key     uuid,
  confirmed_at        timestamptz,
  completed_at        timestamptz,
  cancelled_at        timestamptz,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  unique (customer_id, idempotency_key),
  check (status <> 'cancelled' or char_length(trim(cancellation_reason)) > 0)
);
create index orders_customer_idx on public.orders (customer_id, created_at desc);
create index orders_status_idx on public.orders (status, created_at desc);
create table public.order_items (
  id           uuid primary key default gen_random_uuid(),
  order_id     uuid not null references public.orders(id) on delete cascade,
  product_id   uuid references public.products(id) on delete restrict,
  variant_id   uuid references public.product_variants(id) on delete restrict,
  product_name text not null,
  color_name   text not null default '',
  color_hex    text,
  size_name    text not null default '',
  unit_price   numeric(12,2) not null check (unit_price >= 0),
  unit_cost    numeric(12,2) check (unit_cost >= 0),
  quantity     integer not null check (quantity between 1 and 1000),
  line_total   numeric(12,2) generated always as (unit_price * quantity) stored,
  created_at   timestamptz not null default now()
);
create index order_items_order_idx on public.order_items (order_id);
create index order_items_product_idx on public.order_items (product_id);
create index order_items_variant_idx on public.order_items (variant_id);
create table public.order_status_history (
  id          uuid primary key default gen_random_uuid(),
  order_id    uuid not null references public.orders(id) on delete cascade,
  from_status text,
  to_status   text not null,
  note        text not null default '',
  changed_by  uuid references public.profiles(id) on delete set null,
  created_at  timestamptz not null default clock_timestamp()
);
create index order_status_history_order_idx on public.order_status_history (order_id, created_at);
create table public.custom_requests (
  id             uuid primary key default gen_random_uuid(),
  customer_id    uuid not null references public.customers(id) on delete restrict,
  product_id     uuid references public.products(id) on delete set null,
  order_id       uuid unique references public.orders(id) on delete restrict,
  title          text not null check (char_length(title) between 3 and 160),
  description    text not null check (char_length(description) between 10 and 4000),
  color_note     text not null default '',
  size_note      text not null default '',
  measurements   jsonb not null default '{}'::jsonb check (jsonb_typeof(measurements) = 'object'),
  quantity       integer not null default 1 check (quantity between 1 and 1000),
  budget         numeric(12,2) check (budget >= 0),
  needed_by      date,
  status         text not null default 'submitted' check (status in
                 ('submitted','under_review','quoted','accepted','rejected','cancelled')),
  quoted_price   numeric(12,2) check (quoted_price >= 0),  -- per piece
  staff_response text not null default '',
  reviewed_by    uuid references public.profiles(id) on delete set null,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  check (status not in ('quoted','accepted') or quoted_price is not null),
  check (status <> 'accepted' or order_id is not null)
);
create index custom_requests_customer_idx on public.custom_requests (customer_id, created_at desc);
create index custom_requests_status_idx on public.custom_requests (status, created_at desc);
create table public.custom_request_images (
  id           uuid primary key default gen_random_uuid(),
  request_id   uuid not null references public.custom_requests(id) on delete cascade,
  storage_path text not null unique,
  created_at   timestamptz not null default now()
);
create index custom_request_images_request_idx on public.custom_request_images (request_id);

-- =============== INVENTORY ===============
create table public.inventory (
  id                  uuid primary key default gen_random_uuid(),
  variant_id          uuid not null unique references public.product_variants(id) on delete cascade,
  quantity            integer not null default 0 constraint inventory_quantity_not_negative check (quantity >= 0),
  low_stock_threshold integer not null default 5 check (low_stock_threshold >= 0),
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);
create table public.inventory_movements (
  id              uuid primary key default gen_random_uuid(),
  variant_id      uuid not null references public.product_variants(id) on delete restrict,
  movement_type   text not null check (movement_type in ('stock_in','stock_out','adjustment','order_confirmed','order_cancelled')),
  quantity_change integer not null check (quantity_change <> 0),
  quantity_after  integer not null check (quantity_after >= 0),
  reason          text not null check (char_length(trim(reason)) > 0),
  order_id        uuid references public.orders(id) on delete restrict,
  staff_id        uuid not null references public.profiles(id) on delete restrict,
  created_at      timestamptz not null default clock_timestamp(),
  check (movement_type not in ('stock_in','order_cancelled') or quantity_change > 0),
  check (movement_type not in ('stock_out','order_confirmed') or quantity_change < 0),
  check (movement_type not in ('order_confirmed','order_cancelled') or order_id is not null)
);
create index inventory_movements_variant_idx on public.inventory_movements (variant_id, created_at desc);
create index inventory_movements_created_idx on public.inventory_movements (created_at desc);
create index inventory_movements_order_idx on public.inventory_movements (order_id);
create index inventory_movements_staff_idx on public.inventory_movements (staff_id);
-- An order takes stock for a variant once, and gives it back once.
create unique index inventory_movements_once_per_order on public.inventory_movements (order_id, variant_id, movement_type)
  where order_id is not null;

-- =============== PRODUCTION ===============
create table public.production_jobs (
  id           uuid primary key default gen_random_uuid(),
  order_id     uuid not null unique references public.orders(id) on delete cascade,
  status       text not null default 'queued' check (status in ('queued','in_progress','on_hold','quality_check','done','cancelled')),
  progress     integer not null default 0 check (progress between 0 and 100),
  due_date     date,
  started_at   timestamptz,
  completed_at timestamptz,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  check (completed_at is null or started_at is null or completed_at >= started_at)
);
create index production_jobs_status_idx on public.production_jobs (status, due_date);
create table public.production_assignments (
  id            uuid primary key default gen_random_uuid(),
  job_id        uuid not null references public.production_jobs(id) on delete cascade,
  staff_id      uuid not null references public.profiles(id) on delete restrict,
  assigned_by   uuid references public.profiles(id) on delete set null,
  assigned_at   timestamptz not null default now(),
  unassigned_at timestamptz
);
create unique index production_assignments_active on public.production_assignments (job_id, staff_id) where unassigned_at is null;
create index production_assignments_staff_idx on public.production_assignments (staff_id) where unassigned_at is null;
create table public.production_updates (
  id                  uuid primary key default gen_random_uuid(),
  job_id              uuid not null references public.production_jobs(id) on delete cascade,
  status              text not null,
  progress            integer not null check (progress between 0 and 100),
  note                text not null default '',
  visible_to_customer boolean not null default false,
  created_by          uuid references public.profiles(id) on delete set null,
  created_at          timestamptz not null default clock_timestamp()
);
create index production_updates_job_idx on public.production_updates (job_id, created_at desc);

-- =============== TRANSACTIONS ===============
create sequence public.transaction_number_seq;
create table public.transactions (
  id                 uuid primary key default gen_random_uuid(),
  transaction_number text not null unique
                     default 'TXN-' || to_char(now(),'YYYY') || '-' || lpad(nextval('public.transaction_number_seq')::text, 6, '0'),
  order_id           uuid not null references public.orders(id) on delete restrict,
  transaction_type   text not null check (transaction_type in ('payment','refund')),
  original_amount    numeric(12,2) not null check (original_amount > 0),
  amount             numeric(12,2) not null check (amount >= 0),  -- after adjustments; 0 = voided
  payment_method     text not null check (payment_method in ('cash','bank_transfer','e_wallet','card_terminal','other')),
  reference          text not null default '',
  paid_at            timestamptz not null,
  recorded_by        uuid not null references public.profiles(id) on delete restrict,
  idempotency_key    uuid unique,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
create index transactions_order_idx on public.transactions (order_id);
create index transactions_paid_at_idx on public.transactions (paid_at desc);
create table public.transaction_adjustments (
  id              uuid primary key default gen_random_uuid(),
  transaction_id  uuid not null references public.transactions(id) on delete restrict,
  previous_amount numeric(12,2) not null,
  new_amount      numeric(12,2) not null check (new_amount >= 0),
  reason          text not null check (char_length(trim(reason)) > 0),
  adjusted_by     uuid not null references public.profiles(id) on delete restrict,
  created_at      timestamptz not null default clock_timestamp(),
  check (new_amount <> previous_amount)
);
create index transaction_adjustments_txn_idx on public.transaction_adjustments (transaction_id, created_at);

-- =============== VIRTUAL TRY-ON ===============
create table public.tryon_sessions (
  id               uuid primary key default gen_random_uuid(),
  customer_id      uuid not null references public.customers(id) on delete cascade,
  product_id       uuid references public.products(id) on delete set null,
  product_name     text not null,
  consent_id       uuid not null references public.consent_records(id) on delete restrict,
  status           text not null default 'queued' check (status in ('queued','processing','completed','failed')),
  stage            text not null default 'queued',
  progress         integer not null default 0 check (progress between 0 and 100),
  cloth_type       text not null check (cloth_type in ('upper','lower','overall')),
  seed             bigint not null,
  inference_job_id text,
  error_code       text,
  error_message    text,
  attempts         integer not null default 0,
  inference_ms     integer check (inference_ms >= 0),
  is_saved         boolean not null default false,
  locked_until     timestamptz,
  started_at       timestamptz,
  completed_at     timestamptz,
  expires_at       timestamptz not null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);
create index tryon_sessions_customer_idx on public.tryon_sessions (customer_id, created_at desc);
create index tryon_sessions_queue_idx on public.tryon_sessions (created_at) where status in ('queued','processing');
create index tryon_sessions_expiry_idx on public.tryon_sessions (expires_at) where not is_saved;
create table public.tryon_images (
  id           uuid primary key default gen_random_uuid(),
  session_id   uuid not null references public.tryon_sessions(id) on delete cascade,
  kind         text not null check (kind in ('person','garment')),
  bucket       text not null check (bucket in ('customer-uploads','product-images')),
  storage_path text not null,
  width        integer not null check (width > 0),
  height       integer not null check (height > 0),
  created_at   timestamptz not null default now(),
  unique (session_id, kind)
);
create table public.tryon_results (
  id            uuid primary key default gen_random_uuid(),
  session_id    uuid not null unique references public.tryon_sessions(id) on delete cascade,
  storage_path  text not null unique,
  width         integer not null check (width > 0),
  height        integer not null check (height > 0),
  model_version text not null,
  parameters    jsonb not null default '{}'::jsonb,
  created_at    timestamptz not null default now()
);

-- =============== COLOR RECOMMENDATIONS ===============
create table public.skin_tone_analyses (
  id                 uuid primary key default gen_random_uuid(),
  customer_id        uuid not null references public.customers(id) on delete cascade,
  consent_id         uuid not null references public.consent_records(id) on delete restrict,
  lab_l              double precision not null check (lab_l between 0 and 100),
  lab_a              double precision not null,
  lab_b              double precision not null,
  skin_hex           text not null check (skin_hex ~ '^#[0-9A-F]{6}$'),
  hue_angle          double precision not null,
  ita                double precision not null,
  depth              text not null,
  estimated_undertone text not null check (estimated_undertone in ('warm','cool','neutral')),
  undertone_override text check (undertone_override in ('warm','cool','neutral')),
  confidence         double precision not null check (confidence between 0 and 1),
  metrics            jsonb not null default '{}'::jsonb,
  algorithm_version  text not null,
  is_saved           boolean not null default false,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
create index skin_tone_analyses_customer_idx on public.skin_tone_analyses (customer_id, created_at desc);
create table public.color_recommendations (
  id          uuid primary key default gen_random_uuid(),
  analysis_id uuid not null references public.skin_tone_analyses(id) on delete cascade,
  kind        text not null check (kind in ('recommended','alternative')),
  rank        integer not null check (rank > 0),
  name        text not null,
  hex         text not null check (hex ~ '^#[0-9A-F]{6}$'),
  score       double precision not null,
  explanation text not null,
  created_at  timestamptz not null default now(),
  unique (analysis_id, kind, rank)
);
create table public.saved_color_palettes (
  id          uuid primary key default gen_random_uuid(),
  customer_id uuid not null references public.customers(id) on delete cascade,
  analysis_id uuid references public.skin_tone_analyses(id) on delete set null,
  name        text not null check (char_length(name) between 1 and 80),
  undertone   text not null check (undertone in ('warm','cool','neutral')),
  colors      jsonb not null check (jsonb_typeof(colors) = 'array'),
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  unique (customer_id, name)
);

-- =============== REPORTING, AUDIT, SETTINGS ===============
create table public.generated_reports (
  id           uuid primary key default gen_random_uuid(),
  report_type  text not null,
  format       text not null check (format in ('pdf','csv')),
  parameters   jsonb not null default '{}'::jsonb,
  row_count    integer not null check (row_count >= 0),
  generated_by uuid references public.profiles(id) on delete set null,
  created_at   timestamptz not null default now()
);
create index generated_reports_created_idx on public.generated_reports (created_at desc);
create table public.audit_logs (
  id          bigint generated always as identity primary key,
  actor_id    uuid references public.profiles(id) on delete set null,
  actor_email text not null default '',
  action      text not null,
  entity_type text not null,
  entity_id   text not null default '',
  details     jsonb not null default '{}'::jsonb,
  ip_address  inet,
  created_at  timestamptz not null default clock_timestamp()
);
create index audit_logs_created_idx on public.audit_logs (created_at desc);
create index audit_logs_entity_idx on public.audit_logs (entity_type, entity_id);
create index audit_logs_actor_idx on public.audit_logs (actor_id);
create table public.system_settings (
  key         text primary key,
  value       jsonb not null,
  description text not null default '',
  updated_by  uuid references public.profiles(id) on delete set null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

-- updated_at triggers for every table that has the column
do $$
declare t text;
begin
  for t in select table_name from information_schema.columns
           where table_schema = 'public' and column_name = 'updated_at' loop
    execute format('create trigger touch_updated_at before update on public.%I
                    for each row execute function private.touch_updated_at()', t);
  end loop;
end $$;
