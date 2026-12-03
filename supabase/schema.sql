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
    achievements text not null default '',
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
    created_at timestamptz not null default current_timestamp,
    updated_at timestamptz not null default current_timestamp
);

create index if not exists jobs_user_updated on jobs (user_id, updated_at desc, id desc);

-- Block the public Supabase REST API (anon key). The app connects as the
-- database owner through DATABASE_URL, which bypasses RLS.
alter table users enable row level security;
alter table jobs enable row level security;
