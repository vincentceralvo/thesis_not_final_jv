-- =====================================================================
-- Rules the database itself guarantees, whichever client writes to it.
-- =====================================================================

-- ---------- new sign-ups always become customers ----------
-- The role is never read from user metadata, which the user controls.
create or replace function private.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id, role_id, email, full_name)
  values (new.id, (select id from public.roles where key = 'customer'), coalesce(new.email, ''),
          left(coalesce(new.raw_user_meta_data ->> 'full_name', ''), 120));
  insert into public.customers (profile_id) values (new.id);
  return new;
end $$;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function private.handle_new_user();

create or replace function private.sync_user_email() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  update public.profiles set email = new.email where id = new.id;
  return new;
end $$;
create trigger on_auth_user_email_changed after update of email on auth.users
  for each row when (old.email is distinct from new.email) execute function private.sync_user_email();

-- ---------- stock changes only through the movement ledger ----------
create or replace function private.apply_inventory_movement() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.inventory (variant_id) values (new.variant_id) on conflict (variant_id) do nothing;
  -- UPDATE takes the row lock, so concurrent movements queue up here.
  update public.inventory set quantity = quantity + new.quantity_change
   where variant_id = new.variant_id returning quantity into new.quantity_after;
  return new;
end $$;
create trigger apply_inventory_movement before insert on public.inventory_movements
  for each row execute function private.apply_inventory_movement();

create or replace function private.guard_inventory_quantity() returns trigger
language plpgsql set search_path = '' as $$
begin
  if pg_trigger_depth() < 2 and (tg_op = 'INSERT' and new.quantity <> 0
      or tg_op = 'UPDATE' and new.quantity is distinct from old.quantity) then
    raise exception 'Change stock by inserting an inventory movement' using errcode = 'integrity_constraint_violation';
  end if;
  return new;
end $$;
create trigger guard_inventory_quantity before insert or update on public.inventory
  for each row execute function private.guard_inventory_quantity();

-- Every variant has exactly one stock row, starting at zero.
create or replace function private.create_inventory_row() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.inventory (variant_id, low_stock_threshold)
  values (new.id, coalesce((select (value #>> '{}')::integer from public.system_settings where key = 'low_stock_threshold'), 5));
  return new;
end $$;
create trigger create_inventory_row after insert on public.product_variants
  for each row execute function private.create_inventory_row();

-- ---------- every order status change is recorded ----------
-- The backend sets app.actor_id and app.status_note for the current transaction.
create or replace function private.record_order_status() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if tg_op = 'INSERT' or new.status is distinct from old.status then
    insert into public.order_status_history (order_id, from_status, to_status, note, changed_by)
    values (new.id, case when tg_op = 'UPDATE' then old.status end, new.status,
            coalesce(current_setting('app.status_note', true), ''),
            nullif(current_setting('app.actor_id', true), '')::uuid);
  end if;
  return new;
end $$;
create trigger record_order_status after insert or update of status on public.orders
  for each row execute function private.record_order_status();

-- ---------- money: adjustments drive amounts, amounts drive payment status ----------
create or replace function private.transaction_defaults() returns trigger
language plpgsql set search_path = '' as $$
begin new.amount := new.original_amount; return new; end $$;
create trigger transaction_defaults before insert on public.transactions
  for each row execute function private.transaction_defaults();

create or replace function private.apply_transaction_adjustment() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  select amount into new.previous_amount from public.transactions where id = new.transaction_id for update;
  update public.transactions set amount = new.new_amount where id = new.transaction_id;
  return new;
end $$;
create trigger apply_transaction_adjustment before insert on public.transaction_adjustments
  for each row execute function private.apply_transaction_adjustment();

create or replace function private.guard_transaction() returns trigger
language plpgsql set search_path = '' as $$
begin
  if (new.order_id, new.transaction_type, new.original_amount, new.recorded_by, new.transaction_number)
     is distinct from (old.order_id, old.transaction_type, old.original_amount, old.recorded_by, old.transaction_number)
     or (new.amount is distinct from old.amount and pg_trigger_depth() < 2) then
    raise exception 'Correct a transaction by inserting a transaction adjustment' using errcode = 'integrity_constraint_violation';
  end if;
  return new;
end $$;
create trigger guard_transaction before update on public.transactions
  for each row execute function private.guard_transaction();

create or replace function private.refresh_payment_status() returns trigger
language plpgsql security definer set search_path = '' as $$
declare paid numeric; refunded numeric; due numeric;
begin
  select total into due from public.orders where id = new.order_id for update;
  select coalesce(sum(amount) filter (where transaction_type = 'payment'), 0),
         coalesce(sum(amount) filter (where transaction_type = 'refund'), 0)
    into paid, refunded from public.transactions where order_id = new.order_id;
  if refunded > paid then
    raise exception 'Refunds cannot exceed payments' using errcode = 'check_violation';
  end if;
  update public.orders set payment_status = case
      when refunded > 0 and paid - refunded = 0 then 'refunded'
      when paid - refunded <= 0 then 'unpaid'
      when paid - refunded < due then 'partially_paid'
      else 'paid' end
   where id = new.order_id;
  return new;
end $$;
create trigger refresh_payment_status after insert or update of amount on public.transactions
  for each row execute function private.refresh_payment_status();

-- ---------- append-only records ----------
create trigger append_only before update or delete on public.inventory_movements
  for each row execute function private.forbid_change();
create trigger append_only before update or delete on public.transaction_adjustments
  for each row execute function private.forbid_change();
create trigger no_delete before delete on public.transactions
  for each row execute function private.forbid_change();
-- Audit rows keep actor_email; only the actor link may be cleared when an account is deleted.
create or replace function private.guard_audit_log() returns trigger
language plpgsql set search_path = '' as $$
begin
  if tg_op = 'UPDATE' and new.actor_id is null
     and (to_jsonb(new) - 'actor_id') = (to_jsonb(old) - 'actor_id') then return new; end if;
  raise exception 'audit_logs is append-only' using errcode = 'integrity_constraint_violation';
end $$;
create trigger append_only before update or delete on public.audit_logs
  for each row execute function private.guard_audit_log();
