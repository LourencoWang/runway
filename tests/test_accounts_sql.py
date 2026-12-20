"""supabase/accounts.sql on a throwaway local Postgres, set up like Supabase (roles anon, authenticated, service_role,
an auth schema with auth.users and auth.uid(), Supabase's default grants). Checks: the script runs twice; people see and
change only their own rows; they can't write last_state, user_id or the alert history; the input checks and the
300-company cap hold; settings rows appear for new accounts; delete_my_account() deletes only the caller; the public key
can't read anything, including the lookup log. Never touches the live database.
Needs the Postgres server programs (initdb, pg_ctl, psql) and must not run as root (Postgres refuses).
Run from the repo root: python3 tests/test_accounts_sql.py"""
import glob, os, shutil, subprocess, sys, tempfile, time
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
create table public.lookups (id bigint generated always as identity primary key, company_number text);
insert into auth.users values ('{A}', 'a@example.com'), ('{B}', 'b@example.com');
"""
def run_sql(port, sql, ok=True):
    r = subprocess.run([PSQL, "-h", tmp, "-p", str(port), "-U", "postgres", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-qAt", "-c", sql],
                       capture_output=True, text=True)
    return r
bad = []
def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond: bad.append(what)
def as_user(uid, sql):
    claims = '{"sub":"%s","role":"authenticated"}' % uid
    return f"begin; set local role authenticated; set local request.jwt.claims = '{claims}'; {sql}; commit;"
def as_anon(sql):
    return f"begin; set local role anon; {sql}; commit;"

tmp = tempfile.mkdtemp(prefix="rwsql")
port = 55000 + os.getpid() % 900
subprocess.run([INITDB, "-D", tmp + "/d", "-A", "trust", "-U", "postgres"], check=True, capture_output=True)
subprocess.run([PG_CTL, "-D", tmp + "/d", "-o", f"-p {port} -k {tmp} -c listen_addresses=", "-l", tmp + "/log", "-w", "start"], check=True, capture_output=True)
try:
    r = run_sql(port, SETUP); check(r.returncode == 0, "Supabase-like setup " + r.stderr.strip())
    script = open(os.path.join(ROOT, "supabase/accounts.sql")).read()
    for k in (1, 2):
        r = run_sql(port, script); check(r.returncode == 0, f"script runs (time {k}) " + (r.stderr.strip()[-600:] if r.returncode else ""))
    q = lambda sql: run_sql(port, sql)
    out = lambda r: r.stdout.strip()
    # settings rows
    check(out(q("select count(*) from public.alert_prefs")) == "2", "existing accounts got a settings row")
    q("insert into auth.users values ('33333333-3333-3333-3333-333333333333', 'c@example.com')")
    check(out(q("select email_alerts::text || weekly_digest::text from public.alert_prefs where user_id = '33333333-3333-3333-3333-333333333333'")) == "truefalse",
          "a new account gets a settings row (alerts on, weekly off)")
    # own rows
    r = q(as_user(A, "insert into public.watch_items (company_number, name, grp, note, amount_owed) values ('12345678', 'ALPHA LTD', 'Suppliers', 'hi', 1500.5)"))
    check(r.returncode == 0, "a person can save a company " + r.stderr.strip())
    r = q(as_user(B, "insert into public.watch_items (company_number, name) values ('SC123456', 'BETA LTD')"))
    check(r.returncode == 0, "another person can save one too " + r.stderr.strip())
    check(out(q(as_user(A, "select string_agg(company_number, ',') from public.watch_items"))).startswith("12345678")
          and "SC123456" not in out(q(as_user(A, "select string_agg(company_number, ',') from public.watch_items"))), "people see only their own rows")
    check(out(q(as_user(A, "select grp from public.watch_items"))) == "Suppliers" and
          out(q(as_user(B, "select grp from public.watch_items"))) == "Clients", "group defaults to Clients")
    r = q(as_user(A, "update public.watch_items set note = 'changed' where company_number = 'SC123456' returning 1"))
    check(out(q("select note from public.watch_items where company_number = 'SC123456'")) == "", "can't change someone else's row")
    r = q(as_user(A, "delete from public.watch_items where company_number = 'SC123456'"))
    check(out(q("select count(*) from public.watch_items where company_number = 'SC123456'")) == "1", "can't delete someone else's row")
    before = out(q("select updated_at from public.watch_items where company_number = '12345678'"))
    time.sleep(0.05)
    r = q(as_user(A, "update public.watch_items set note = 'new note', amount_owed = null where company_number = '12345678'"))
    check(r.returncode == 0 and out(q("select note from public.watch_items where company_number = '12345678'")) == "new note", "can change own note")
    check(out(q("select updated_at from public.watch_items where company_number = '12345678'")) != before, "updated_at moves on change")
    # forbidden columns
    for sql, what in (("update public.watch_items set last_state = '{}' where company_number = '12345678'", "last_state"),
                      ("update public.watch_items set user_id = '%s' where company_number = '12345678'" % B, "user_id"),
                      ("update public.watch_items set created_at = now() where company_number = '12345678'", "created_at"),
                      ("insert into public.watch_items (user_id, company_number) values ('%s', '87654321')" % B, "someone else's user_id on insert"),
                      ("insert into public.watch_items (company_number, last_state) values ('87654321', '{}')", "last_state on insert"),
                      ("update public.alert_prefs set unsubscribe_token = gen_random_uuid()", "the unsubscribe token"),
                      ("insert into public.alert_events (user_id, kind) values ('%s', 'x')" % A, "alert history"),
                      ("update public.alert_events set emailed_at = now()", "alert history (update)")):
        r = q(as_user(A, sql)); check(r.returncode != 0 and "permission denied" in r.stderr, f"can't write {what}")
    # prefs
    r = q(as_user(A, "update public.alert_prefs set email_alerts = false, weekly_digest = true"))
    check(out(q(f"select email_alerts::text || weekly_digest::text from public.alert_prefs where user_id = '{A}'")) == "falsetrue", "can change own email settings")
    check(out(q(f"select email_alerts::text from public.alert_prefs where user_id = '{B}'")) == "true", "didn't touch anyone else's settings")
    check(out(q(as_user(A, "select count(*) from public.alert_prefs"))) == "1", "sees only own settings")
    q("delete from public.alert_prefs where user_id = '%s'" % A)
    r = q(as_user(A, "insert into public.alert_prefs (email_alerts) values (false)"))
    check(r.returncode == 0 and out(q(f"select count(*) from public.alert_prefs where user_id = '{A}'")) == "1", "can create own settings row if missing " + r.stderr.strip())
    # alert events readable
    q(f"insert into public.alert_events (user_id, company_number, kind) values ('{A}', '12345678', 'band_up'), ('{B}', 'SC123456', 'gazette')")
    check(out(q(as_user(A, "select string_agg(kind, ',') from public.alert_events"))) == "band_up", "sees only own alert history")
    check(out(q(as_user(A, "select count(*) from public.watch_items where last_state is null"))) == "1", "can read last_state")
    # input checks
    for sql, what in (("insert into public.watch_items (company_number) values ('1234567')", "7-character number"),
                      ("insert into public.watch_items (company_number) values ('sc123456')", "lower-case number"),
                      ("insert into public.watch_items (company_number) values ('12345678 ')", "number with a space"),
                      ("update public.watch_items set note = repeat('x', 1001)", "1,001-character note"),
                      ("update public.watch_items set grp = repeat('x', 41)", "41-character group"),
                      ("update public.watch_items set grp = ''", "empty group"),
                      ("update public.watch_items set amount_owed = -1", "negative amount"),
                      ("update public.watch_items set amount_owed = 10000000001", "amount over 10 billion")):
        r = q(as_user(A, sql)); check(r.returncode != 0 and "violates check constraint" in r.stderr, f"refuses {what}")
    r = q(as_user(A, "update public.watch_items set note = repeat('x', 1000), grp = repeat('y', 40), amount_owed = 10000000000"))
    check(r.returncode == 0, "accepts the limits exactly " + r.stderr.strip())
    # cap
    r = q(as_user(A, "insert into public.watch_items (company_number) select lpad(g::text, 8, '0') from generate_series(1, 299) g"))
    check(r.returncode == 0 and out(q(f"select count(*) from public.watch_items where user_id = '{A}'")) == "300", "can fill up to 300 " + r.stderr.strip())
    r = q(as_user(A, "insert into public.watch_items (company_number) values ('ZZ000001')"))
    check(r.returncode != 0 and "runway_cap" in r.stderr, "the 301st is refused")
    r = q(as_user(B, "insert into public.watch_items (company_number) values ('ZZ000001')"))
    check(r.returncode == 0, "someone else's cap is separate")
    # anon
    for t in ("watch_items", "alert_prefs", "alert_events", "lookups"):
        r = q(as_anon(f"select count(*) from public.{t}")); check(r.returncode != 0 and "permission denied" in r.stderr, f"the public key can't read {t}")
    r = q(as_anon("select public.delete_my_account()")); check(r.returncode != 0 and "permission denied" in r.stderr, "the public key can't call delete_my_account")
    r = q("grant select on public.lookups to anon, authenticated; insert into public.lookups (company_number) values ('12345678')")
    check(out(q(as_user(A, "select count(*) from public.lookups"))) == "0", "even with a grant, row-level security hides the lookup log")
    check(out(q("select relrowsecurity::text from pg_class where oid = 'public.lookups'::regclass")) == "true", "lookup log has row-level security on")
    # trigger functions can't be called
    r = q(as_user(A, "select public.runway_watch_cap()")); check(r.returncode != 0, "trigger functions can't be called directly")
    # delete
    r = q(as_user(A, "select public.delete_my_account()"))
    check(r.returncode == 0, "delete_my_account runs " + r.stderr.strip())
    check(out(q(f"select count(*) from auth.users where id = '{A}'")) == "0", "the caller's account is gone")
    check(out(q(f"select (select count(*) from public.watch_items where user_id = '{A}') + (select count(*) from public.alert_prefs where user_id = '{A}') + (select count(*) from public.alert_events where user_id = '{A}')")) == "0",
          "and everything stored about them")
    check(out(q(f"select count(*) from auth.users where id = '{B}'")) == "1" and out(q(f"select count(*) from public.watch_items where user_id = '{B}'")) == "2",
          "nobody else's account or companies were touched")
    r = q("begin; set local role authenticated; select public.delete_my_account(); commit;")
    check(r.returncode != 0 and "Not signed in" in r.stderr and out(q("select count(*) from auth.users")) == "2", "with no signed-in user it deletes nothing")
    r = q(f"select prosecdef::text || array_to_string(proconfig, ',') from pg_proc where proname = 'delete_my_account'")
    check(out(r) == "truesearch_path=\"\"", "delete_my_account is security definer with a fixed search_path")
finally:
    subprocess.run([PG_CTL, "-D", tmp + "/d", "-m", "immediate", "stop"], capture_output=True)
    shutil.rmtree(tmp, ignore_errors=True)
print("PASS" if not bad else f"FAIL {bad}"); sys.exit(1 if bad else 0)
