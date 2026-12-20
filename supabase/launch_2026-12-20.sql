-- Runway accounts: saved companies, email alert settings and alert history.
--
-- What this script does, in plain English:
--   * Makes three tables. watch_items holds the companies each person saves (with a group, a note and an amount
--     they are owed). alert_prefs holds each person's email settings. alert_events holds the changes the daily
--     alert job has found for them.
--   * Turns on row-level security, so a signed-in person can only ever see and change their own rows, and someone
--     who is not signed in can see nothing at all.
--   * Limits what people can write: only the company number, name, group, note and amount owed on a saved company,
--     and only the two on/off email settings. The daily job's own columns (last_state, the alert history, the
--     unsubscribe token) can be read by the person but written only with the secret key.
--   * Checks what goes in: company numbers are 8 capital letters or digits, notes up to 1,000 characters, group
--     names up to 40, amounts owed from 0 to 10 billion pounds, and at most 300 saved companies per person.
--   * Gives every new account its email settings row, and adds delete_my_account(), which deletes the signed-in
--     person's account and, with it, everything above.
--   * Makes sure nobody with the public key can read the lookup log the Worker writes (public.lookups).
--
-- Safe to run more than once: every step checks what is already there. Run it in Supabase > SQL Editor.

begin;

-- ---------------------------------------------------------------------------------------------------------------
-- Tables
-- ---------------------------------------------------------------------------------------------------------------
create table if not exists public.watch_items (
  user_id        uuid not null default auth.uid() references auth.users (id) on delete cascade,
  company_number text not null,
  name           text,
  grp            text not null default 'Clients',
  note           text,
  amount_owed    numeric(14,2),
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  last_state     jsonb,
  primary key (user_id, company_number)
);

create table if not exists public.alert_prefs (
  user_id           uuid primary key default auth.uid() references auth.users (id) on delete cascade,
  email_alerts      boolean not null default true,
  weekly_digest     boolean not null default false,
  unsubscribe_token uuid not null default gen_random_uuid(),
  updated_at        timestamptz not null default now()
);

create table if not exists public.alert_events (
  id             bigint generated always as identity primary key,
  user_id        uuid not null references auth.users (id) on delete cascade,
  company_number text,
  kind           text not null,
  detail         jsonb,
  created_at     timestamptz not null default now(),
  emailed_at     timestamptz
);

create index if not exists alert_events_user_created on public.alert_events (user_id, created_at desc);
create index if not exists alert_events_not_emailed on public.alert_events (created_at) where emailed_at is null;
create unique index if not exists alert_prefs_unsubscribe_token on public.alert_prefs (unsubscribe_token);

-- ---------------------------------------------------------------------------------------------------------------
-- Input checks (dropped and added again, so running the script twice is fine)
-- ---------------------------------------------------------------------------------------------------------------
alter table public.watch_items drop constraint if exists watch_items_company_number_check;
alter table public.watch_items add  constraint watch_items_company_number_check check (company_number ~ '^[A-Z0-9]{8}$');
alter table public.watch_items drop constraint if exists watch_items_name_check;
alter table public.watch_items add  constraint watch_items_name_check check (name is null or char_length(name) <= 300);
alter table public.watch_items drop constraint if exists watch_items_grp_check;
alter table public.watch_items add  constraint watch_items_grp_check check (char_length(grp) between 1 and 40);
alter table public.watch_items drop constraint if exists watch_items_note_check;
alter table public.watch_items add  constraint watch_items_note_check check (note is null or char_length(note) <= 1000);
alter table public.watch_items drop constraint if exists watch_items_amount_owed_check;
alter table public.watch_items add  constraint watch_items_amount_owed_check check (amount_owed is null or (amount_owed >= 0 and amount_owed <= 10000000000));
alter table public.alert_events drop constraint if exists alert_events_kind_check;
alter table public.alert_events add  constraint alert_events_kind_check check (char_length(kind) between 1 and 60);

-- ---------------------------------------------------------------------------------------------------------------
-- updated_at is set by the database on every change
-- ---------------------------------------------------------------------------------------------------------------
create or replace function public.runway_touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

drop trigger if exists watch_items_touch on public.watch_items;
create trigger watch_items_touch before update on public.watch_items
  for each row execute function public.runway_touch_updated_at();
drop trigger if exists alert_prefs_touch on public.alert_prefs;
create trigger alert_prefs_touch before update on public.alert_prefs
  for each row execute function public.runway_touch_updated_at();

-- ---------------------------------------------------------------------------------------------------------------
-- At most 300 saved companies per person. The lock stops two saves at the same moment from both getting through.
-- ---------------------------------------------------------------------------------------------------------------
create or replace function public.runway_watch_cap() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('runway_watch_cap:' || new.user_id::text, 0));
  if (select count(*) from public.watch_items w where w.user_id = new.user_id) >= 300 then
    raise exception 'runway_cap: You can save up to 300 companies.' using errcode = 'P0001';
  end if;
  return new;
end $$;

drop trigger if exists watch_items_cap on public.watch_items;
create trigger watch_items_cap before insert on public.watch_items
  for each row execute function public.runway_watch_cap();

-- ---------------------------------------------------------------------------------------------------------------
-- Every new account gets its email settings row (alerts on, weekly summary off), and existing accounts get one now.
-- ---------------------------------------------------------------------------------------------------------------
create or replace function public.runway_new_user_prefs() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.alert_prefs (user_id) values (new.id) on conflict (user_id) do nothing;
  return new;
end $$;

drop trigger if exists runway_new_user_prefs on auth.users;
create trigger runway_new_user_prefs after insert on auth.users
  for each row execute function public.runway_new_user_prefs();

insert into public.alert_prefs (user_id) select id from auth.users on conflict (user_id) do nothing;

-- ---------------------------------------------------------------------------------------------------------------
-- Row-level security: each signed-in person sees and changes only their own rows
-- ---------------------------------------------------------------------------------------------------------------
alter table public.watch_items  enable row level security;
alter table public.alert_prefs  enable row level security;
alter table public.alert_events enable row level security;

drop policy if exists "own rows: read"   on public.watch_items;
drop policy if exists "own rows: add"    on public.watch_items;
drop policy if exists "own rows: change" on public.watch_items;
drop policy if exists "own rows: remove" on public.watch_items;
create policy "own rows: read"   on public.watch_items for select to authenticated using ((select auth.uid()) = user_id);
create policy "own rows: add"    on public.watch_items for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "own rows: change" on public.watch_items for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "own rows: remove" on public.watch_items for delete to authenticated using ((select auth.uid()) = user_id);

drop policy if exists "own row: read"   on public.alert_prefs;
drop policy if exists "own row: add"    on public.alert_prefs;
drop policy if exists "own row: change" on public.alert_prefs;
create policy "own row: read"   on public.alert_prefs for select to authenticated using ((select auth.uid()) = user_id);
create policy "own row: add"    on public.alert_prefs for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "own row: change" on public.alert_prefs for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

drop policy if exists "own rows: read" on public.alert_events;
create policy "own rows: read" on public.alert_events for select to authenticated using ((select auth.uid()) = user_id);

-- ---------------------------------------------------------------------------------------------------------------
-- Column-level permissions. Supabase grants everything on new tables to anon and authenticated by default, so take
-- it all away first, then give back only what the site needs. The secret key (service_role) keeps full access for
-- the daily alert job.
-- ---------------------------------------------------------------------------------------------------------------
revoke all on table public.watch_items, public.alert_prefs, public.alert_events from anon, authenticated, public;

grant select on table public.watch_items to authenticated;
grant insert (company_number, name, grp, note, amount_owed) on table public.watch_items to authenticated;
grant update (company_number, name, grp, note, amount_owed) on table public.watch_items to authenticated;
grant delete on table public.watch_items to authenticated;

grant select on table public.alert_prefs to authenticated;
grant insert (email_alerts, weekly_digest) on table public.alert_prefs to authenticated;
grant update (email_alerts, weekly_digest) on table public.alert_prefs to authenticated;

grant select on table public.alert_events to authenticated;

grant all on table public.watch_items, public.alert_prefs, public.alert_events to service_role;

-- Trigger functions are not for calling directly
revoke all on function public.runway_touch_updated_at() from public, anon, authenticated;
revoke all on function public.runway_watch_cap()        from public, anon, authenticated;
revoke all on function public.runway_new_user_prefs()   from public, anon, authenticated;

-- ---------------------------------------------------------------------------------------------------------------
-- delete_my_account(): deletes the signed-in person's account. Their saved companies, settings and alert history go
-- with it (on delete cascade). It can only ever delete the account of whoever calls it.
-- ---------------------------------------------------------------------------------------------------------------
create or replace function public.delete_my_account() returns void
language plpgsql security definer set search_path = '' as $$
declare
  me uuid := auth.uid();
begin
  if me is null then
    raise exception 'Not signed in' using errcode = '42501';
  end if;
  delete from auth.users where id = me;
end $$;

revoke all on function public.delete_my_account() from public, anon;
grant execute on function public.delete_my_account() to authenticated;

-- ---------------------------------------------------------------------------------------------------------------
-- The Worker's lookup log: row-level security on with no policies, so the public key can never read or write it.
-- (The Worker uses the secret key, which is not affected.)
-- ---------------------------------------------------------------------------------------------------------------
alter table if exists public.lookups enable row level security;
do $$
begin
  if to_regclass('public.lookups') is not null then
    execute 'revoke all on table public.lookups from anon, authenticated';
  end if;
end $$;

commit;

-- Runway alerts: the unsubscribe link and the 12-month clean-up of alert history.
-- Run after supabase/accounts.sql (it uses the tables made there).
--
-- What this script does, in plain English:
--   * Adds unsubscribe(token), which the unsubscribe link in every alert email calls. It turns off both alert emails and
--     the weekly summary for the account whose settings hold that random code. It works without signing in, it says
--     nothing back (not even whether the code matched anything), and it can't do anything else.
--   * Adds runway_delete_old_alert_events(), which deletes alert history older than 12 months, and asks pg_cron to run
--     it every night at 03:29 UTC. If pg_cron isn't turned on, the script says so and carries on: turn it on in
--     Supabase > Database > Extensions (pg_cron), then run this script again. The daily alert job also deletes old
--     alert history on every run, so the 12-month promise holds either way.
--
-- Safe to run more than once. Run it in Supabase > SQL Editor.

begin;

create or replace function public.unsubscribe(token uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if token is null then return; end if;
  update public.alert_prefs set email_alerts = false, weekly_digest = false where unsubscribe_token = token;
end $$;

revoke all on function public.unsubscribe(uuid) from public;
grant execute on function public.unsubscribe(uuid) to anon, authenticated, service_role;

create or replace function public.runway_delete_old_alert_events() returns integer
language plpgsql security definer set search_path = '' as $$
declare n integer;
begin
  delete from public.alert_events where created_at < now() - interval '12 months';
  get diagnostics n = row_count;
  return n;
end $$;

revoke all on function public.runway_delete_old_alert_events() from public, anon, authenticated;
grant execute on function public.runway_delete_old_alert_events() to service_role;

do $$
begin
  if exists (select 1 from pg_catalog.pg_extension where extname = 'pg_cron') then
    -- schedule() with a job name replaces an earlier job of the same name, so running this twice is fine
    perform cron.schedule('runway-delete-old-alert-events', '29 3 * * *', 'select public.runway_delete_old_alert_events()');
  else
    raise notice 'pg_cron is not turned on, so the nightly clean-up of alert history was not scheduled. Turn on pg_cron (Database > Extensions) and run this script again.';
  end if;
end $$;

commit;

-- lookup log: allow kind 'resolve' (pasted links)
alter table public.lookups drop constraint if exists lookups_kind_check;
alter table public.lookups add constraint lookups_kind_check check (kind in ('lookup', 'batch', 'search', 'resolve'));

-- December 2026: page visits. One row per page opened on runwaycheck.co.uk, sent by assets/visit.js through the lookup service
-- (GET /visit). Only the page's path (no query string), the other website the visitor came from (its address only), a
-- campaign tag if the link had one (?ref= or ?utm_source=), the same anonymous daily visitor code as the lookup log, and the
-- country. No IP address, no cookies. Browsers that send Global Privacy Control or Do Not Track are not counted.
create table if not exists public.page_views (
  id         bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  page       text not null,   -- e.g. /check.html
  referrer   text,            -- the other website's address only, e.g. www.google.com
  ref        text,            -- campaign tag from ?ref= or ?utm_source=
  visitor    text,            -- anonymous: changes every day, no IP stored
  country    text
);
create index if not exists page_views_created_at on public.page_views (created_at desc);
alter table public.page_views enable row level security;   -- no policies: the public keys can't read or write it
revoke all on table public.page_views from anon, authenticated;
grant select, insert on table public.page_views to service_role;

-- Day by day: visits, unique visitors, and how many came from search engines or other sites
create or replace view public.daily_visits with (security_invoker = true) as
select created_at::date as day,
       count(*) as page_views,
       count(distinct visitor) as visitors,
       count(distinct visitor) filter (where referrer ~ '(google|bing|duckduckgo|yahoo|ecosia|brave)\.') as from_search,
       count(distinct visitor) filter (where referrer is not null and referrer !~ '(google|bing|duckduckgo|yahoo|ecosia|brave)\.') as from_other_sites
from public.page_views group by 1 order by 1 desc;
revoke all on public.daily_visits from anon, authenticated;
grant select on public.daily_visits to service_role;

select cron.schedule('runway-delete-old-page-views', '19 3 * * *',
  $$delete from public.page_views where created_at < now() - interval '24 months'$$);
