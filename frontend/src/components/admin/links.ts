import { LayoutDashboard, ScrollText, Settings, UsersRound, type LucideIcon } from "lucide-react";

/** Admin pages with the permission each one needs. The API checks the same permission. */
export const ADMIN_LINKS: { href: string; label: string; perm: string; icon: LucideIcon }[] = [
  { href: "/admin", label: "Dashboard", perm: "dashboard.view", icon: LayoutDashboard },
  { href: "/admin/staff", label: "Staff and roles", perm: "staff.manage", icon: UsersRound },
  { href: "/admin/audit-logs", label: "Audit logs", perm: "audit.view", icon: ScrollText },
  { href: "/admin/settings", label: "System settings", perm: "settings.manage", icon: Settings },
];
