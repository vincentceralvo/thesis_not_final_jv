insert into public.roles (key, name, description, is_staff) values
  ('customer',         'Customer',         'Shops, orders and uses the AI features', false),
  ('administrator',    'Administrator',    'Full access, including staff accounts, audit logs and settings', true),
  ('manager',          'Manager',          'Runs catalog, orders, production, transactions and reports', true),
  ('inventory_staff',  'Inventory Staff',  'Maintains products and stock', true),
  ('production_staff', 'Production Staff', 'Works on made-to-order jobs', true);

insert into public.permissions (key, description) values
  ('dashboard.view',      'View the admin dashboard'),
  ('products.view',       'View all products, including drafts and archived'),
  ('products.manage',     'Add, edit and archive products, categories, colors and sizes'),
  ('inventory.view',      'View stock and movement history'),
  ('inventory.manage',    'Record stock-in, stock-out and adjustments'),
  ('orders.view',         'View all orders and custom requests'),
  ('orders.manage',       'Confirm, reject, cancel and update orders; answer custom requests'),
  ('production.view',     'View the production queue'),
  ('production.update',   'Update assigned production jobs'),
  ('production.manage',   'Assign staff and manage every production job'),
  ('customers.view',      'View customer records and histories'),
  ('transactions.view',   'View transactions'),
  ('transactions.manage', 'Record and adjust transactions'),
  ('reports.view',        'View and export reports'),
  ('staff.manage',        'Manage user accounts, roles and permissions'),
  ('audit.view',          'View audit logs'),
  ('settings.manage',     'Change system settings');

insert into public.role_permissions (role_id, permission_key)
select r.id, p.key from public.roles r join public.permissions p on
  r.key = 'administrator'
  or (r.key = 'manager' and p.key not in ('staff.manage','audit.view','settings.manage'))
  or (r.key = 'inventory_staff' and p.key in ('dashboard.view','products.view','products.manage','inventory.view','inventory.manage'))
  or (r.key = 'production_staff' and p.key in ('dashboard.view','production.view','production.update'));

insert into public.system_settings (key, value, description) values
  ('store_name',              '"Taupe Atelier"', 'Shown in the header, emails and reports'),
  ('currency',                '"PHP"',           'ISO 4217 currency code used for display'),
  ('pickup_address',          '""',              'Shown to customers when an order is ready'),
  ('contact_email',           '""',              'Shown to customers for questions'),
  ('low_stock_threshold',     '5',               'Default threshold for new variants'),
  ('tryon_retention_days',    '30',              'Unsaved try-on photos and results are deleted after this many days'),
  ('tryon_daily_limit',       '10',              'Try-on generations allowed per customer per day'),
  ('privacy_policy_version',  '"1.0"',           'Customers must consent again when this changes');
