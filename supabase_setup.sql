-- ClearTrade — Supabase database setup
-- Paste this whole file into Supabase → SQL Editor → New query → Run.
-- It is safe to run more than once.
--
-- Passwords are NOT stored here. Supabase Auth stores them (hashed) in its own private
-- auth.users table and keeps its own refresh-token sessions in auth.sessions.
-- The tables below hold the app-level data: a profile per user and a log of logins.

-- ---------------------------------------------------------------- profiles
create table if not exists public.profiles (
  id            uuid primary key references auth.users (id) on delete cascade,
  email         text,
  full_name     text,
  avatar_url    text,
  provider      text,                        -- 'email' or 'google'
  created_at    timestamptz not null default now(),
  last_login_at timestamptz
);

alter table public.profiles enable row level security;

drop policy if exists "Users read own profile"   on public.profiles;
drop policy if exists "Users insert own profile" on public.profiles;
drop policy if exists "Users update own profile" on public.profiles;

create policy "Users read own profile"   on public.profiles for select using (auth.uid() = id);
create policy "Users insert own profile" on public.profiles for insert with check (auth.uid() = id);
create policy "Users update own profile" on public.profiles for update using (auth.uid() = id) with check (auth.uid() = id);

-- Create a profile automatically whenever someone signs up (email or Google).
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id, email, full_name, avatar_url, provider)
  values (
    new.id,
    new.email,
    coalesce(new.raw_user_meta_data ->> 'full_name', new.raw_user_meta_data ->> 'name'),
    coalesce(new.raw_user_meta_data ->> 'avatar_url', new.raw_user_meta_data ->> 'picture'),
    coalesce(new.raw_app_meta_data ->> 'provider', 'email')
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- ------------------------------------------------------------ user_sessions
-- One row per login. expires_at is always started_at + 1 day; ended_at is filled in on sign-out.
create table if not exists public.user_sessions (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references auth.users (id) on delete cascade,
  provider    text,
  user_agent  text,
  started_at  timestamptz not null default now(),
  expires_at  timestamptz not null default (now() + interval '1 day'),
  ended_at    timestamptz
);

create index if not exists user_sessions_user_idx on public.user_sessions (user_id, started_at desc);

alter table public.user_sessions enable row level security;

drop policy if exists "Users read own sessions"   on public.user_sessions;
drop policy if exists "Users insert own sessions" on public.user_sessions;
drop policy if exists "Users update own sessions" on public.user_sessions;

create policy "Users read own sessions"   on public.user_sessions for select using (auth.uid() = user_id);
create policy "Users insert own sessions" on public.user_sessions for insert with check (auth.uid() = user_id);
create policy "Users update own sessions" on public.user_sessions for update using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- --------------------------------------------------------------- user_state
-- Each person's learning profile, modules, paper trades and tutor chat. The server reads and writes
-- it with the user's own login, so row level security keeps everyone to their own row.
create table if not exists public.user_state (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  state      jsonb not null,
  updated_at timestamptz not null default now()
);

alter table public.user_state enable row level security;

drop policy if exists "Users read own state"   on public.user_state;
drop policy if exists "Users insert own state" on public.user_state;
drop policy if exists "Users update own state" on public.user_state;

create policy "Users read own state"   on public.user_state for select using (auth.uid() = user_id);
create policy "Users insert own state" on public.user_state for insert with check (auth.uid() = user_id);
create policy "Users update own state" on public.user_state for update using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- ---------------------------------------------------------------- permissions
-- Some Supabase projects don't give signed-in users access to new tables automatically.
-- The row level security policies above still limit everyone to their own rows.
grant select, insert, update on public.profiles      to authenticated;
grant select, insert, update on public.user_sessions to authenticated;
grant select, insert, update on public.user_state    to authenticated;

-- ------------------------------------------------------------ delete account
-- Lets a signed-in user delete their own account. Their profile, login history and saved data
-- are removed with it (they all reference auth.users with "on delete cascade").
create or replace function public.delete_my_account()
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null then
    raise exception 'Not signed in';
  end if;
  delete from auth.users where id = auth.uid();
end;
$$;

revoke all on function public.delete_my_account() from public, anon;
grant execute on function public.delete_my_account() to authenticated;

-- Handy check after you have logged in once:
--   select * from public.profiles;
--   select * from public.user_sessions order by started_at desc;
