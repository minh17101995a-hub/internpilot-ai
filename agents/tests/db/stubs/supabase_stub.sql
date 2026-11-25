-- Minimal stand-in for the Supabase-managed schemas so kit migrations can run on vanilla PostgreSQL.
-- NOT a substitute for validating on a real Supabase project (see docs/PHASE_ACCEPTANCE.md P1-03..P1-06).
create schema if not exists auth;
create table if not exists auth.users (id uuid primary key, email text);
-- Same definition as Supabase's auth.uid(): the legacy per-claim setting first, then the JSON claims PostgREST sets today.
create or replace function auth.uid() returns uuid language sql stable as $$
  select coalesce(nullif(current_setting('request.jwt.claim.sub', true), ''),
                  (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub'))::uuid
$$;
create role anon nologin;
create role authenticated nologin;
create role service_role nologin bypassrls;
grant usage on schema public to anon, authenticated, service_role;
grant usage on schema auth to anon, authenticated, service_role;
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant all on sequences to anon, authenticated, service_role;
-- storage stub
create schema if not exists storage;
create table if not exists storage.buckets (id text primary key, name text not null, public boolean not null default false,
  file_size_limit bigint, allowed_mime_types text[]);  -- the two limit columns exist on Supabase's storage.buckets
create table if not exists storage.objects (id uuid primary key default gen_random_uuid(), bucket_id text references storage.buckets(id), name text not null, owner uuid, created_at timestamptz default now());
create or replace function storage.foldername(name text) returns text[] language sql immutable as $$
  select (string_to_array(name, '/'))[1:array_length(string_to_array(name, '/'), 1) - 1]
$$;
alter table storage.objects enable row level security;
grant usage on schema storage to anon, authenticated, service_role;
grant all on storage.objects, storage.buckets to anon, authenticated, service_role;
