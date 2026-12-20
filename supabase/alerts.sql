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
