-- Runway usage log. Run once in the Supabase SQL editor.
-- The lookup Worker writes one row per lookup or search with the project's secret key; nobody else can read or write.

create table if not exists public.lookups (
  id               bigint generated always as identity primary key,
  created_at       timestamptz not null default now(),
  kind             text not null check (kind in ('lookup', 'batch', 'search', 'resolve')),  -- batch = a row of the portfolio check; resolve = a pasted website or LinkedIn link
  company_number   text,
  query            text,          -- what was typed, for name searches
  status           int,           -- 200 ok, 404 not found, 502 Companies House didn't answer
  company_name     text,
  company_status   text,          -- active, liquidation, dissolved...
  accounts_made_up date,
  read_accounts    boolean,       -- did the Worker read the balance sheet automatically
  results          int,           -- number of matches, for name searches
  error            text,
  visitor          text,          -- anonymous: changes every day, no IP stored
  country          text
);
create index if not exists lookups_created_at on public.lookups (created_at desc);
create index if not exists lookups_company on public.lookups (company_number);
alter table public.lookups enable row level security;   -- no policies: the public keys can't read or write it
-- New Supabase projects don't expose tables to the API automatically, so let the secret key (service_role) write and read
revoke all on table public.lookups from anon, authenticated;
grant select, insert on table public.lookups to service_role;

-- Day by day: lookups, portfolio rows, name searches, unique visitors, different companies
create or replace view public.daily_usage with (security_invoker = true) as
select created_at::date as day,
       count(*) filter (where kind = 'lookup') as lookups,
       count(*) filter (where kind = 'batch')  as portfolio_rows,
       count(*) filter (where kind = 'search') as searches,
       count(distinct visitor)                 as visitors,
       count(distinct company_number)          as companies,
       round(100.0 * avg(case when read_accounts then 1 when read_accounts = false then 0 end), 1) as pct_accounts_read
from public.lookups group by 1 order by 1 desc;

-- Week by week, for the growth chart
create or replace view public.weekly_usage with (security_invoker = true) as
select date_trunc('week', created_at)::date as week_starting,
       count(*) filter (where kind in ('lookup', 'batch')) as lookups,
       count(distinct visitor) as visitor_days
from public.lookups group by 1 order by 1 desc;

-- Most looked-up companies in the last 30 days
create or replace view public.top_companies with (security_invoker = true) as
select company_number, max(company_name) as company_name, count(*) as lookups, count(distinct visitor) as visitors
from public.lookups
where company_number is not null and created_at > now() - interval '30 days'
group by 1 order by 3 desc limit 50;

-- Lookups that failed or couldn't read the accounts, to fix the reader
create or replace view public.problems with (security_invoker = true) as
select created_at, kind, company_number, company_name, status, error, read_accounts
from public.lookups
where status <> 200 or read_accounts = false
order by created_at desc limit 200;

revoke all on public.daily_usage, public.weekly_usage, public.top_companies, public.problems from anon, authenticated;
grant select on public.daily_usage, public.weekly_usage, public.top_companies, public.problems to service_role;

-- Keep the log for 24 months at most (the privacy policy promises this). Runs every night at 03:17 UTC.
create extension if not exists pg_cron;
select cron.schedule('runway-delete-old-lookups', '17 3 * * *',
  $$delete from public.lookups where created_at < now() - interval '24 months'$$);

-- December 2026: /resolve (a pasted company website or LinkedIn link) is logged as kind 'resolve', with only the site's address
-- (or the LinkedIn company name) in `query`. For a table made before then, run once:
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
