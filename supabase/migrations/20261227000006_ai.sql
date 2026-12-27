-- Counts generations per customer and day. Kept apart from tryon_sessions so that deleting a try-on
-- removes the photos at once without resetting the daily limit.
create table public.tryon_usage (
  customer_id uuid not null references public.customers(id) on delete cascade,
  day         date not null,
  count       integer not null default 0 check (count >= 0),
  primary key (customer_id, day)
);
alter table public.tryon_usage enable row level security;
revoke all on public.tryon_usage from anon, authenticated;  -- only the API uses it

-- Styling text written by the OpenAI API for one analysis. Null until the customer asks for it.
alter table public.skin_tone_analyses add column styling_advice jsonb;
