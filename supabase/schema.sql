-- Optional: run in the Supabase SQL Editor. EasyPly also creates these
-- tables automatically on first request, so this file is for reference.

create table if not exists users (
    id serial primary key,
    name text not null,
    email text not null unique,
    password_hash text not null,
    university text not null default '',
    degree text not null default '',
    skills text not null default '',
    projects text not null default '',
    achievements text not null default '',
    cv_text text not null default '',
    cv_filename text not null default '',
    cv_updated_at text not null default '',
    created_at timestamptz not null default current_timestamp
);

create unique index if not exists users_email_lower_idx on users (lower(email));

create table if not exists jobs (
    id serial primary key,
    user_id integer not null references users(id) on delete cascade,
    url text not null default '',
    company text not null default '',
    title text not null,
    location text not null default '',
    application_deadline text not null default '',
    description text not null default '',
    status text not null default 'to_apply',
    follow_up_date text not null default '',
    applied_on text not null default '',
    notes text not null default '',
    cover_letter text not null default '',
    cv_score_json text not null default '',
    tailored_cv_json text not null default '',
    created_at timestamptz not null default current_timestamp,
    updated_at timestamptz not null default current_timestamp
);

create index if not exists jobs_user_updated on jobs (user_id, updated_at desc, id desc);

-- Block the public Supabase REST API (anon key). The app connects as the
-- database owner through DATABASE_URL, which bypasses RLS.
alter table users enable row level security;
alter table jobs enable row level security;

-- ============================================================================
-- Relational Button Click Tracking Tables (normalized 3NF)
-- ============================================================================

-- 1. One row per browser session, linked to an individual user once signed in
create table if not exists tracking_sessions (
    id serial primary key,
    session_key text not null unique,
    user_id integer references users(id) on delete set null,
    locale text not null default 'en',
    theme text not null default 'light',
    user_agent text not null default '',
    started_at timestamptz not null default current_timestamp,
    last_seen_at timestamptz not null default current_timestamp
);

create index if not exists tracking_sessions_user_seen
    on tracking_sessions (user_id, last_seen_at desc);

-- 2. Dimension/catalog table of tracked UI buttons (avoids repeating metadata)
create table if not exists tracked_buttons (
    id serial primary key,
    button_key text not null unique,
    label text not null default '',
    category text not null default 'general',
    created_at timestamptz not null default current_timestamp
);

-- 3. Fact/event table recording every individual user button click
create table if not exists button_click_events (
    id serial primary key,
    user_id integer references users(id) on delete cascade,
    session_id integer not null references tracking_sessions(id) on delete cascade,
    button_id integer not null references tracked_buttons(id) on delete restrict,
    job_id integer references jobs(id) on delete set null,
    page_view text not null default '',
    metadata_json text not null default '{}',
    clicked_at timestamptz not null default current_timestamp
);

create index if not exists button_click_events_user_time
    on button_click_events (user_id, clicked_at desc);
create index if not exists button_click_events_button_time
    on button_click_events (button_id, clicked_at desc);
create index if not exists button_click_events_session_time
    on button_click_events (session_id, clicked_at desc);

alter table tracking_sessions enable row level security;
alter table tracked_buttons enable row level security;
alter table button_click_events enable row level security;

-- Per-user AI usage log for abuse protection and rate limiting
create table if not exists ai_usage_events (
    id serial primary key,
    user_id integer not null references users(id) on delete cascade,
    action text not null,
    created_at timestamptz not null default current_timestamp
);

create index if not exists ai_usage_events_user_time
    on ai_usage_events (user_id, created_at desc);

alter table ai_usage_events enable row level security;

-- Convenience relational views for inspecting per-user clicks in Supabase
create or replace view user_button_clicks_summary
with (security_invoker = true) as
select
    u.id as user_id,
    u.name as user_name,
    u.email as user_email,
    b.button_key,
    b.label as button_label,
    b.category,
    count(e.id) as click_count,
    min(e.clicked_at) as first_clicked_at,
    max(e.clicked_at) as last_clicked_at
from button_click_events e
join users u on u.id = e.user_id
join tracked_buttons b on b.id = e.button_id
group by u.id, u.name, u.email, b.button_key, b.label, b.category;

create or replace view recent_button_clicks
with (security_invoker = true) as
select
    e.id as event_id,
    e.clicked_at,
    u.id as user_id,
    u.name as user_name,
    u.email as user_email,
    s.session_key,
    b.button_key,
    b.label as button_label,
    b.category,
    e.page_view,
    e.job_id,
    j.title as job_title,
    j.company,
    e.metadata_json
from button_click_events e
join tracking_sessions s on s.id = e.session_id
join tracked_buttons b on b.id = e.button_id
left join users u on u.id = e.user_id
left join jobs j on j.id = e.job_id
order by e.clicked_at desc, e.id desc;
