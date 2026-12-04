-- VHSL power points: storage for the nightly build.
-- Run once in the Supabase SQL editor. Re-running is safe.
--
-- The site reads two views and nothing else, so the tables can be reshaped later without
-- touching the front end. Writes use the service role key from GitHub Actions; reads use the
-- anon key, which is public by design and only ever sees these views.

create table if not exists public.slices (
  season        text not null,
  sport         text not null,
  region        text not null,
  as_of         date,
  rated_teams   integer not null default 0,
  member_teams  integer not null default 0,
  games_counted integer not null default 0,
  demo          boolean not null default false,
  rule          jsonb   not null default '{}'::jsonb,
  updated_at    timestamptz not null default now(),
  primary key (season, sport, region)
);

-- One row per team per slice. `payload` is the exact document the page renders (record,
-- rating, rank, and the per-game breakdown), which keeps the arithmetic reproducible from
-- one row instead of reassembling it in the client.
create table if not exists public.teams (
  season  text not null,
  sport   text not null,
  region  text not null,
  team_id text not null,
  name    text not null,
  class   integer,
  district text,
  rating  numeric(6, 2),
  rank    integer,
  payload jsonb not null,
  primary key (season, sport, region, team_id),
  foreign key (season, sport, region) references public.slices (season, sport, region) on delete cascade
);

-- The games themselves: the underlying results every rating is computed from.
create table if not exists public.games (
  season      text not null,
  sport       text not null,
  game_id     text not null,
  played_on   date not null,
  level       text not null default 'varsity',
  home_school text not null,
  away_school text not null,
  home_score  integer not null,
  away_score  integer not null,
  status      text not null,
  is_district boolean not null default false,
  source      text,
  source_url  text,
  primary key (season, sport, game_id)
);

create index if not exists games_by_school on public.games (season, sport, home_school);
create index if not exists games_by_date on public.games (season, sport, played_on);

-- What the masthead menus read.
create or replace view public.slice_index as
select season,
       sport,
       region,
       null::text as file,
       rated_teams,
       member_teams,
       games_counted,
       to_char(as_of, 'YYYY-MM-DD') as as_of,
       (rule ->> 'verified')::boolean as verified
from public.slices;

-- What a standings page reads: one document per slice, the same shape the static build used.
create or replace view public.slice_documents as
select s.season,
       s.sport,
       s.region,
       jsonb_build_object(
         'season', s.season,
         'sport', s.sport,
         'region', s.region,
         'as_of', to_char(s.as_of, 'YYYY-MM-DD'),
         'rated_teams', s.rated_teams,
         'member_teams', s.member_teams,
         'games_counted', s.games_counted,
         'demo', s.demo,
         'rule', s.rule,
         'teams', coalesce(
           (select jsonb_agg(t.payload order by t.rank nulls last, t.name)
              from public.teams t
             where t.season = s.season and t.sport = s.sport and t.region = s.region),
           '[]'::jsonb)
       ) as document
from public.slices s;

-- Read-only for the public key. The tables themselves stay closed; only the views are
-- exposed, so a browser can never read or write a row directly.
alter table public.slices enable row level security;
alter table public.teams  enable row level security;
alter table public.games  enable row level security;

revoke all on public.slice_index from anon, authenticated;
revoke all on public.slice_documents from anon, authenticated;
grant select on public.slice_index to anon, authenticated;
grant select on public.slice_documents to anon, authenticated;

-- PostgREST caches the schema; without this the first request after a fresh run can still
-- answer "Could not find the table" for a view that exists.
notify pgrst, 'reload schema';
