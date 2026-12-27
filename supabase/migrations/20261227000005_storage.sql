-- =====================================================================
-- Storage buckets. Paths in private buckets begin with the owner's folder:
--   customer-uploads/<customer_id>/...   virtual-tryon-results/<customer_id>/...
--   custom-request-references/<customer_id>/...   profile-images/<profile_id>/...
-- All uploads go through Django, which validates and re-encodes each image,
-- so browsers get no insert, update or delete policy on any bucket.
-- =====================================================================
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types) values
  ('product-images',            'product-images',            true,  10485760, array['image/jpeg','image/png','image/webp']),
  ('customer-uploads',          'customer-uploads',          false, 10485760, array['image/jpeg','image/png','image/webp']),
  ('virtual-tryon-results',     'virtual-tryon-results',     false, 10485760, array['image/jpeg','image/png','image/webp']),
  ('custom-request-references', 'custom-request-references', false, 10485760, array['image/jpeg','image/png','image/webp']),
  ('profile-images',            'profile-images',            false,  5242880, array['image/jpeg','image/png','image/webp'])
on conflict (id) do update set public = excluded.public, file_size_limit = excluded.file_size_limit,
  allowed_mime_types = excluded.allowed_mime_types;

create policy "customers read own private images" on storage.objects for select to authenticated
  using (bucket_id in ('customer-uploads','virtual-tryon-results','custom-request-references')
         and (storage.foldername(name))[1] = (select private.my_customer_id())::text);
create policy "users read own profile image" on storage.objects for select to authenticated
  using (bucket_id = 'profile-images' and (storage.foldername(name))[1] = (select auth.uid())::text);
create policy "order staff read custom request references" on storage.objects for select to authenticated
  using (bucket_id = 'custom-request-references' and (select private.has_perm('orders.view')));
