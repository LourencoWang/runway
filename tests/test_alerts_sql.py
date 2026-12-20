"""supabase/alerts.sql on a throwaway local Postgres, set up like Supabase (as tests/test_accounts_sql.py), after
supabase/accounts.sql. Checks: the script runs twice; without pg_cron it says so and carries on; unsubscribe(token) works with
the public key and no sign-in, turns off both email settings for that code only, and says nothing back (a wrong or empty code
changes nothing and looks the same); the public key still can't read anyone's settings; old alert history (over 12 months) is
deleted by runway_delete_old_alert_events(), which only the secret key can call. Never touches the live database.
Needs the Postgres server programs and must not run as root. Run from the repo root: python3 tests/test_alerts_sql.py"""
import glob, os, shutil, subprocess, sys, tempfile
ROOT = os.path.abspath(os.path.dirname(__file__) + "/..")
def find(prog):
    p = shutil.which(prog)
    if p: return p
    c = sorted(glob.glob(f"/usr/lib/postgresql/*/bin/{prog}"))
    return c[-1] if c else None
INITDB, PG_CTL, PSQL = find("initdb"), find("pg_ctl"), find("psql")
if not (INITDB and PG_CTL and PSQL):
    print("SKIP: Postgres server programs not found"); sys.exit(0)
if os.geteuid() == 0:
    print("SKIP: run as a normal user (Postgres won't start as root)"); sys.exit(0)

A, B = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"
SETUP = f"""
create role anon nologin noinherit; create role authenticated nologin noinherit; create role service_role nologin noinherit bypassrls;
create schema auth;
create table auth.users (id uuid primary key, email text);
create function auth.uid() returns uuid language sql stable as $$
  select nullif(coalesce(current_setting('request.jwt.claim.sub', true), (current_setting('request.jwt.claims', true)::jsonb ->> 'sub')), '')::uuid $$;
grant usage on schema public, auth to anon, authenticated, service_role;
grant execute on function auth.uid() to anon, authenticated, service_role;
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant all on functions to anon, authenticated, service_role;
insert into auth.users values ('{A}', 'a@example.com'), ('{B}', 'b@example.com');
"""
bad = []
def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond: bad.append(what)
tmp = tempfile.mkdtemp(prefix="rwalerts")
port = 56000 + os.getpid() % 900
def q(sql):
    return subprocess.run([PSQL, "-h", tmp, "-p", str(port), "-U", "postgres", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-qAt", "-c", sql], capture_output=True, text=True)
out = lambda r: r.stdout.strip()
as_anon = lambda sql: f"begin; set local role anon; {sql}; commit;"
as_service = lambda sql: f"begin; set local role service_role; {sql}; commit;"
def as_user(uid, sql):
    claims = '{"sub":"%s","role":"authenticated"}' % uid
    return f"begin; set local role authenticated; set local request.jwt.claims = '{claims}'; {sql}; commit;"

subprocess.run([INITDB, "-D", tmp + "/d", "-A", "trust", "-U", "postgres"], check=True, capture_output=True)
subprocess.run([PG_CTL, "-D", tmp + "/d", "-o", f"-p {port} -k {tmp} -c listen_addresses=", "-l", tmp + "/log", "-w", "start"], check=True, capture_output=True)
try:
    r = q(SETUP); check(r.returncode == 0, "Supabase-like setup " + r.stderr.strip())
    r = q(open(os.path.join(ROOT, "supabase/accounts.sql")).read()); check(r.returncode == 0, "accounts.sql runs " + r.stderr.strip()[-300:])
    script = open(os.path.join(ROOT, "supabase/alerts.sql")).read()
    for k in (1, 2):
        r = q(script); check(r.returncode == 0, f"alerts.sql runs (time {k}) " + (r.stderr.strip()[-600:] if r.returncode else ""))
    check("pg_cron is not turned on" in r.stderr, "without pg_cron it says so and carries on")
    q(f"update public.alert_prefs set weekly_digest = true")
    ta = out(q(f"select unsubscribe_token from public.alert_prefs where user_id = '{A}'"))
    # wrong, empty and malformed codes
    r = q(as_anon("select public.unsubscribe('99999999-9999-4999-8999-999999999999')"))
    check(r.returncode == 0 and out(r) == "", "a wrong code: no error, nothing said back")
    r = q(as_anon("select public.unsubscribe(null)")); check(r.returncode == 0 and out(r) == "", "an empty code: no error, nothing said back")
    check(out(q("select count(*) from public.alert_prefs where email_alerts and weekly_digest")) == "2", "a wrong or empty code changes nothing")
    r = q(as_anon("select public.unsubscribe('not-a-code')")); check(r.returncode != 0 and "invalid input syntax for type uuid" in r.stderr, "a malformed code is refused by its type")
    # the right code, no sign-in
    r = q(as_anon(f"select public.unsubscribe('{ta}')"))
    check(r.returncode == 0 and out(r) == "", "the public key can unsubscribe with the code, without signing in, and gets nothing back")
    check(out(q(f"select email_alerts::text || weekly_digest::text from public.alert_prefs where user_id = '{A}'")) == "falsefalse", "both alert emails and the weekly summary are off")
    check(out(q(f"select email_alerts::text || weekly_digest::text from public.alert_prefs where user_id = '{B}'")) == "truetrue", "nobody else's settings changed")
    r = q(as_anon(f"select public.unsubscribe('{ta}')")); check(r.returncode == 0, "using the link twice is fine")
    r = q(as_anon("select count(*) from public.alert_prefs")); check(r.returncode != 0 and "permission denied" in r.stderr, "the public key still can't read anyone's settings")
    r = q(as_user(B, f"select public.unsubscribe('{ta}')")); check(r.returncode == 0, "a signed-in person can use a link too")
    r = q("select prosecdef::text || array_to_string(proconfig, ',') from pg_proc where proname = 'unsubscribe'")
    check(out(r) == "truesearch_path=\"\"", "unsubscribe is security definer with a fixed search_path")
    # 12-month clean-up
    q(f"""insert into public.alert_events (user_id, company_number, kind, created_at) values
          ('{A}', '12345678', 'gazette', now() - interval '13 months'), ('{A}', '12345678', 'status', now() - interval '11 months'),
          ('{B}', '87654321', 'band_change', now() - interval '400 days'), ('{B}', '87654321', 'new_charge', now())""")
    for who, f in (("public key", as_anon), ("signed-in person", lambda s: as_user(A, s))):
        r = q(f("select public.runway_delete_old_alert_events()")); check(r.returncode != 0 and "permission denied" in r.stderr, f"the {who} can't run the clean-up")
    r = q(as_service("select public.runway_delete_old_alert_events()"))
    check(r.returncode == 0 and out(r) == "2", "the clean-up deletes the 2 alerts older than 12 months")
    check(out(q("select string_agg(kind, ',' order by kind) from public.alert_events")) == "new_charge,status", "and keeps the newer ones")
finally:
    subprocess.run([PG_CTL, "-D", tmp + "/d", "-m", "immediate", "stop"], capture_output=True)
    shutil.rmtree(tmp, ignore_errors=True)
print("PASS" if not bad else f"FAIL {bad}"); sys.exit(1 if bad else 0)
