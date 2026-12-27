import { manage, sql } from "./helpers";

/** Accounts and catalog that every test shares. */
export default async function setup() {
  for (const [email, name, role] of [["admin@example.com", "Ada Admin", "administrator"], ["manager@example.com", "Mara Santos", "manager"], ["tailor@example.com", "Teo Reyes", "production_staff"]]) {
    await fetch("http://127.0.0.1:54321/auth/v1/signup", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password: "Password123", data: { full_name: name } }) });
    sql(`update auth.users set email_confirmed_at = coalesce(email_confirmed_at, now()) where email = '${email}'`);
    sql(`update public.profiles set role_id = (select id from public.roles where key = '${role}') where email = '${email}'`);
  }
  manage("seed_demo");
  // Earlier runs sell this shirt, so put it back in stock.
  manage("shell", "-c", `
from accounts.models import Profile
from inventory.models import Stock
from inventory.services import move_stock
stock = Stock.objects.get(variant__product__slug="everyday-cotton-tee", variant__color__name="Charcoal", variant__size__name="L")
if stock.quantity < 20:
    move_stock(stock.variant_id, 20, "stock_in", "Restock for browser tests", Profile.objects.get(email="admin@example.com").id)
`);
}
