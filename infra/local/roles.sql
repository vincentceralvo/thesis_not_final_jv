\set pw `echo "$POSTGRES_PASSWORD"`
alter user authenticator with password :'pw';
alter user supabase_auth_admin with password :'pw';
alter user supabase_storage_admin with password :'pw';
