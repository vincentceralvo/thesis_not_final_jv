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
