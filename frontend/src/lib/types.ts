export type Role = { id: string; key: string; name: string; is_staff: boolean };
export type Me = {
  id: string; email: string; full_name: string; phone: string; address?: string; role: Role;
  avatar_url: string | null; permissions: string[]; created_at: string;
};
export type Store = {
  store_name: string; currency: string; pickup_address: string; contact_email: string;
  privacy_policy_version: string; tryon_retention_days: number;
};
export type UserRow = Omit<Me, "permissions" | "avatar_url" | "address"> & { is_active: boolean };
export type RoleDetail = Role & { description: string; permissions: string[]; user_count: number };
export type AuditRow = {
  id: number; actor_email: string; action: string; entity_type: string; entity_id: string;
  details: Record<string, unknown>; ip_address: string | null; created_at: string;
};
export type Setting = { key: string; value: string | number; description: string; updated_at: string };
export type Consent = { id: string; purpose: "virtual_tryon" | "skin_tone_analysis"; policy_version: string; granted_at: string };

// ---------- catalog ----------
export type Color = { id: string; name: string; hex: string };
export type Size = { id: string; name: string; sort_order: number };
export type Category = { id: string; name: string; slug: string; description: string; sort_order: number; is_active: boolean; product_count: number };
export type ProductImage = { id: string; url: string; color_id: string | null; alt_text: string; is_primary: boolean; is_garment: boolean; width: number; height: number };
export type ProductType = "ready_made" | "made_to_order";
export type TryOnType = "upper" | "lower" | "overall";
export type CatalogProduct = {
  id: string; name: string; slug: string; category: { name: string; slug: string }; product_type: ProductType; status: string; price: string;
  is_featured: boolean; tryon_type: TryOnType | null; image: ProductImage | null; colors: Color[]; in_stock: boolean;
};
export type CatalogVariant = { id: string; sku: string; color: Color; size: Size; in_stock: boolean; max_quantity: number };
export type CatalogDetail = CatalogProduct & { description: string; production_days: number | null; images: ProductImage[]; variants: CatalogVariant[] };
export type CatalogFilters = { categories: Category[]; colors: Color[]; sizes: Size[]; price: { min: string | null; max: string | null } };
export type AdminProduct = {
  id: string; name: string; slug: string; description: string; category_id: string; category_name: string; product_type: ProductType;
  status: "draft" | "active" | "archived"; price: string; cost_price: string | null; is_featured: boolean; tryon_type: TryOnType | null;
  production_days: number | null; images: ProductImage[];
  variants: { id: string; sku: string; color: Color; size: Size; is_active: boolean; quantity: number }[]; updated_at: string;
};

// ---------- inventory ----------
export type Stock = {
  id: string; variant_id: string; sku: string; product_id: string; product_name: string; product_status: string; color: Color; size: string;
  quantity: number; low_stock_threshold: number; is_low: boolean;
};
export type Movement = {
  id: string; sku: string; product_name: string; variant_label: string; movement_type: string; quantity_change: number; quantity_after: number;
  reason: string; order_id: string | null; order_number: string | null; staff_name: string; created_at: string;
};

// ---------- orders ----------
export type OrderStatus = "pending" | "confirmed" | "in_production" | "quality_checking" | "ready_for_pickup" | "completed" | "cancelled";
export type OrderItem = {
  id: string; product_name: string; color_name: string; color_hex: string | null; size_name: string; unit_price: string; quantity: number;
  line_total: string; image: ProductImage | null;
};
export type Order = {
  id: string; order_number: string; order_type: "ready_made" | "made_to_order" | "custom"; status: OrderStatus; payment_status: string;
  total: string; paid: string; balance: string; items: OrderItem[]; created_at: string;
  customer?: { id: string; name: string; email: string; phone: string };
};
export type OrderDetail = Order & {
  customer_note: string; cancellation_reason: string | null;
  history: { id: string; from_status: OrderStatus | null; to_status: OrderStatus; note: string; created_at: string; changed_by?: string | null }[];
  transactions: { id: string; transaction_number: string; transaction_type: "payment" | "refund"; amount: string; payment_method: string; paid_at: string }[];
  production: null | {
    status: string; progress: number; due_date: string | null; started_at: string | null; completed_at: string | null;
    updates: { id: string; status: string; progress: number; note: string; created_at: string }[];
  };
  can_cancel: boolean; next_statuses?: OrderStatus[]; production_job_id?: string | null; custom_request_id?: string | null;
};
export type CustomRequest = {
  id: string; title: string; description: string; product_name: string | null; color_note: string; size_note: string;
  measurements: Record<string, number>; quantity: number; budget: string | null; needed_by: string | null;
  status: "submitted" | "under_review" | "quoted" | "accepted" | "rejected" | "cancelled"; quoted_price: string | null; quoted_total: string | null;
  staff_response: string; order_id: string | null; order_number: string | null; images: { id: string; url: string }[]; created_at: string;
  customer?: { id: string; name: string; email: string; phone: string };
};

// ---------- production, transactions, customers ----------
export type Job = {
  id: string; order_id: string; order_number: string; order_status: OrderStatus; order_type: string; status: string; progress: number;
  due_date: string | null; started_at: string | null; completed_at: string | null; is_overdue: boolean;
  items: { name: string; color: string; size: string; quantity: number }[]; assignees: { id: string; name: string }[];
};
export type JobDetail = Job & {
  customer_note: string;
  updates: { id: string; status: string; progress: number; note: string; visible_to_customer: boolean; created_by: string | null; created_at: string }[];
  request: null | { title: string; description: string; measurements: Record<string, number>; color_note: string; size_note: string; images: string[] };
};
export type Purchase = {
  id: string; transaction_number: string; order_id: string; order_number: string; transaction_type: "payment" | "refund"; amount: string;
  payment_method: string; reference: string; paid_at: string;
};
export type Transaction = Purchase & {
  original_amount: string; customer_name: string; recorded_by: string;
  adjustments: { id: string; previous_amount: string; new_amount: string; reason: string; adjusted_by: string; created_at: string }[];
};
export type Customer = {
  id: string; full_name: string; email: string; phone: string; address: string; is_active: boolean; order_count: number; request_count: number;
  last_order_at: string | null; total_spent: string | null; created_at: string;
};

// ---------- try-on and colors ----------
export type TryOn = {
  id: string; status: "queued" | "processing" | "completed" | "failed"; stage: string; progress: number; error: { code: string; message: string } | null;
  product: { id: string; slug: string; name: string; price: string; available: boolean } | null; product_name: string;
  person_url: string | null; garment_url: string | null; result_url: string | null; is_saved: boolean; inference_ms: number | null;
  created_at: string; completed_at: string | null; expires_at: string;
};
export type TryOnLimits = { available: boolean; daily_limit: number; remaining: number };
export type Undertone = "warm" | "cool" | "neutral";
export type RecommendedColor = { name: string; hex: string; explanation: string; score: number };
export type Analysis = {
  id: string; skin_hex: string; depth: string; undertone: Undertone; estimated_undertone: Undertone; undertone_override: Undertone | null;
  confidence: number; measurements: { lab: [number, number, number]; hue_angle: number; ita: number; limits: { cool_below: number; warm_above: number } };
  warnings: string[]; recommended: RecommendedColor[]; alternatives: RecommendedColor[]; styling_advice: { text: string; written_at: string } | null;
  is_saved: boolean; algorithm_version: string; created_at: string;
};
export type MatchedProduct = CatalogProduct & { matches: { color_id: string; color: string; hex: string; recommended: string; difference: number }[] };
export type Palette = { id: string; analysis_id: string | null; name: string; undertone: Undertone; colors: { name: string; hex: string }[]; created_at: string };

// ---------- dashboard and reports ----------
export type DashboardData = {
  date_from: string; date_to: string;
  customers?: { total: number; new: number };
  orders?: { total: number; by_status: Record<OrderStatus, number>; placed: number; placed_by_status: Record<OrderStatus, number>; recent: Order[] };
  best_sellers?: { name: string; category: string; units: number; orders: number; revenue: string }[];
  products?: { total: number; active: number; categories: { name: string; count: number }[] };
  inventory?: { variants: number; units: number; value: string; out: number; low: number; no_cost: number };
  sales?: { payments: string; refunds: string; net: string; count: number; change: number | null; all_time: string; group: "day" | "week" | "month"; trend: { period: string; net: string }[]; recent: Transaction[] };
  production?: { mine: boolean; open: number; late: number; by_status: Record<string, number> };
};
export type Kind = "text" | "money" | "number" | "date" | "datetime" | "percent" | "status";
export type ReportInfo = {
  key: string; title: string; description: string; dates: boolean; search: string; columns: { key: string; label: string; kind: Kind }[];
  choices: { name: string; label: string; options: string[]; default: string }[];
};
export type ReportData = {
  filters: { start: string | null; end: string | null }; rows: Record<string, string | number | null>[]; note: string;
  chart: { form: "line" | "bar"; title: string; kind: Kind; rows: { label: string; value: string | number }[] } | null;
  summary: { label: string; value: string | number | null; kind: Kind }[];
};
