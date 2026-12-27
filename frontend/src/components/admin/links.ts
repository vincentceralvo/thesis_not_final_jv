import { ChartColumn, ClipboardList, Factory, History, LayoutDashboard, Package, PencilRuler, ReceiptText, ScrollText, Settings, Tags, UserRound, UsersRound, Warehouse, type LucideIcon } from "lucide-react";

/** Admin pages with the permission each one needs. The API checks the same permission. */
export const ADMIN_LINKS: { href: string; label: string; perm: string; icon: LucideIcon }[] = [
  { href: "/admin", label: "Dashboard", perm: "dashboard.view", icon: LayoutDashboard },
  { href: "/admin/orders", label: "Orders", perm: "orders.view", icon: ClipboardList },
  { href: "/admin/custom-requests", label: "Custom requests", perm: "orders.view", icon: PencilRuler },
  { href: "/admin/production", label: "Production", perm: "production.view", icon: Factory },
  { href: "/admin/products", label: "Products", perm: "products.view", icon: Package },
  { href: "/admin/categories", label: "Categories", perm: "products.view", icon: Tags },
  { href: "/admin/inventory", label: "Inventory", perm: "inventory.view", icon: Warehouse },
  { href: "/admin/inventory-movements", label: "Movement history", perm: "inventory.view", icon: History },
  { href: "/admin/customers", label: "Customers", perm: "customers.view", icon: UserRound },
  { href: "/admin/transactions", label: "Transactions", perm: "transactions.view", icon: ReceiptText },
  { href: "/admin/reports", label: "Reports", perm: "reports.view", icon: ChartColumn },
  { href: "/admin/staff", label: "Staff and roles", perm: "staff.manage", icon: UsersRound },
  { href: "/admin/audit-logs", label: "Audit logs", perm: "audit.view", icon: ScrollText },
  { href: "/admin/settings", label: "System settings", perm: "settings.manage", icon: Settings },
];
