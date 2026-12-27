-- =====================================================================
-- Row Level Security
-- Django is the only writer (it connects as a trusted role and enforces
-- permissions itself). These policies protect the Supabase Data API, which
-- anyone holding the public key can reach. Nothing is writable there except
-- a customer's own saved palettes and basic profile fields.
-- =====================================================================
create or replace function private.has_perm(perm text) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.profiles p
    join public.roles r on r.id = p.role_id and r.is_staff
    join public.role_permissions rp on rp.role_id = r.id
    where p.id = (select auth.uid()) and p.is_active and rp.permission_key = perm)
$$;
create or replace function private.my_customer_id() returns uuid
language sql stable security definer set search_path = '' as $$
  select c.id from public.customers c join public.profiles p on p.id = c.profile_id
  where p.id = (select auth.uid()) and p.is_active
$$;
create or replace function private.owns_order(oid uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.orders o where o.id = oid and o.customer_id = private.my_customer_id())
$$;
create or replace function private.is_assigned(jid uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.production_assignments a
                 where a.job_id = jid and a.staff_id = (select auth.uid()) and a.unassigned_at is null)
$$;
create or replace function private.is_published(pid uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.products p join public.product_categories c on c.id = p.category_id
                 where p.id = pid and p.status = 'active' and c.is_active)
$$;

revoke all on all functions in schema private from public;
grant usage on schema private to anon, authenticated;
grant execute on function private.is_published(uuid) to anon, authenticated;
grant execute on function private.has_perm(text), private.my_customer_id(), private.owns_order(uuid),
  private.is_assigned(uuid) to anon, authenticated;

-- Supabase grants broad table rights by default. Start from nothing.
revoke all on all tables in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    execute format('alter table public.%I enable row level security', t);
  end loop;
end $$;

-- ---------- public catalog ----------
grant select on public.product_categories, public.product_colors, public.product_sizes,
                public.product_variants, public.product_images to anon, authenticated;
grant select (id, category_id, name, slug, description, product_type, status, price, is_featured,
              tryon_type, production_days, created_at, updated_at) on public.products to anon, authenticated;  -- never cost_price
create policy "published categories" on public.product_categories for select to anon, authenticated
  using (is_active or (select private.has_perm('products.view')));
create policy "colors are public" on public.product_colors for select to anon, authenticated using (true);
create policy "sizes are public" on public.product_sizes for select to anon, authenticated using (true);
create policy "published products" on public.products for select to anon, authenticated
  using (private.is_published(id) or (select private.has_perm('products.view')));
create policy "published variants" on public.product_variants for select to anon, authenticated
  using ((is_active and private.is_published(product_id)) or (select private.has_perm('products.view')));
create policy "published images" on public.product_images for select to anon, authenticated
  using (private.is_published(product_id) or (select private.has_perm('products.view')));

-- ---------- everything below needs a signed-in user ----------
grant select on public.roles, public.permissions, public.role_permissions, public.profiles, public.customers,
  public.customer_preferences, public.consent_records, public.inventory, public.inventory_movements,
  public.orders, public.order_status_history, public.custom_requests, public.custom_request_images,
  public.production_jobs, public.production_assignments, public.production_updates, public.transactions,
  public.transaction_adjustments, public.tryon_sessions, public.tryon_images, public.tryon_results,
  public.skin_tone_analyses, public.color_recommendations, public.saved_color_palettes,
  public.generated_reports, public.audit_logs, public.system_settings to authenticated;
grant select (id, order_id, product_id, variant_id, product_name, color_name, color_hex, size_name,
              unit_price, quantity, line_total, created_at) on public.order_items to authenticated;  -- never unit_cost
grant update (full_name, phone) on public.profiles to authenticated;
grant insert (customer_id, analysis_id, name, undertone, colors), update (name), delete
  on public.saved_color_palettes to authenticated;

create policy "staff read roles" on public.roles for select to authenticated using ((select private.has_perm('staff.manage')));
create policy "staff read permissions" on public.permissions for select to authenticated using ((select private.has_perm('staff.manage')));
create policy "staff read role permissions" on public.role_permissions for select to authenticated using ((select private.has_perm('staff.manage')));

create policy "read own profile" on public.profiles for select to authenticated
  using (id = (select auth.uid()) or (select private.has_perm('staff.manage'))
         or ((select private.has_perm('customers.view')) and exists (select 1 from public.customers c where c.profile_id = profiles.id)));
create policy "update own profile" on public.profiles for update to authenticated
  using (id = (select auth.uid()) and is_active) with check (id = (select auth.uid()));

create policy "own customer" on public.customers for select to authenticated
  using (profile_id = (select auth.uid()) or (select private.has_perm('customers.view')));
create policy "own preferences" on public.customer_preferences for select to authenticated
  using (customer_id = (select private.my_customer_id()));
create policy "own consents" on public.consent_records for select to authenticated
  using (customer_id = (select private.my_customer_id()));

create policy "inventory staff" on public.inventory for select to authenticated using ((select private.has_perm('inventory.view')));
create policy "inventory staff" on public.inventory_movements for select to authenticated using ((select private.has_perm('inventory.view')));

create policy "own orders" on public.orders for select to authenticated
  using (customer_id = (select private.my_customer_id()) or (select private.has_perm('orders.view')));
create policy "own order items" on public.order_items for select to authenticated
  using (private.owns_order(order_id) or (select private.has_perm('orders.view')));
create policy "own order history" on public.order_status_history for select to authenticated
  using (private.owns_order(order_id) or (select private.has_perm('orders.view')));
create policy "own custom requests" on public.custom_requests for select to authenticated
  using (customer_id = (select private.my_customer_id()) or (select private.has_perm('orders.view')));
create policy "own custom request images" on public.custom_request_images for select to authenticated
  using (exists (select 1 from public.custom_requests r where r.id = request_id));  -- inherits the policy above

create policy "production staff" on public.production_jobs for select to authenticated
  using (private.owns_order(order_id) or (select private.has_perm('production.manage'))
         or ((select private.has_perm('production.view')) and private.is_assigned(id)));
create policy "production staff" on public.production_assignments for select to authenticated
  using ((select private.has_perm('production.manage')) or staff_id = (select auth.uid()));
create policy "production updates" on public.production_updates for select to authenticated
  using ((select private.has_perm('production.manage'))
         or ((select private.has_perm('production.view')) and private.is_assigned(job_id))
         or (visible_to_customer and exists (select 1 from public.production_jobs j
                                             where j.id = job_id and private.owns_order(j.order_id))));

create policy "own transactions" on public.transactions for select to authenticated
  using (private.owns_order(order_id) or (select private.has_perm('transactions.view')));
create policy "finance staff" on public.transaction_adjustments for select to authenticated
  using ((select private.has_perm('transactions.view')));

-- Photographs and skin analyses: the customer only. No staff role can read them.
create policy "own try-ons" on public.tryon_sessions for select to authenticated using (customer_id = (select private.my_customer_id()));
create policy "own try-on images" on public.tryon_images for select to authenticated
  using (exists (select 1 from public.tryon_sessions s where s.id = session_id));
create policy "own try-on results" on public.tryon_results for select to authenticated
  using (exists (select 1 from public.tryon_sessions s where s.id = session_id));
create policy "own analyses" on public.skin_tone_analyses for select to authenticated using (customer_id = (select private.my_customer_id()));
create policy "own recommendations" on public.color_recommendations for select to authenticated
  using (exists (select 1 from public.skin_tone_analyses a where a.id = analysis_id));
create policy "own palettes: read" on public.saved_color_palettes for select to authenticated using (customer_id = (select private.my_customer_id()));
create policy "own palettes: add" on public.saved_color_palettes for insert to authenticated with check (
  customer_id = (select private.my_customer_id())
  and (analysis_id is null or exists (select 1 from public.skin_tone_analyses a where a.id = analysis_id)));
create policy "own palettes: rename" on public.saved_color_palettes for update to authenticated
  using (customer_id = (select private.my_customer_id())) with check (customer_id = (select private.my_customer_id()));
create policy "own palettes: delete" on public.saved_color_palettes for delete to authenticated using (customer_id = (select private.my_customer_id()));

create policy "report staff" on public.generated_reports for select to authenticated using ((select private.has_perm('reports.view')));
create policy "auditors" on public.audit_logs for select to authenticated using ((select private.has_perm('audit.view')));
create policy "settings admins" on public.system_settings for select to authenticated using ((select private.has_perm('settings.manage')));
