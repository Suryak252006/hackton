alter table matches
alter table room_players
alter table leaderboard
alter table users
-- Enable UUID generation
create extension if not exists pgcrypto;

-- Users
create table if not exists users (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    wins int not null default 0 check (wins >= 0),
    matches_played int not null default 0 check (matches_played >= 0),
    highest_score int not null default 0 check (highest_score >= 0),
    created_at timestamp not null default now()
);

-- Rooms / lobbies
create table if not exists rooms (
    id uuid primary key default gen_random_uuid(),
    code text not null unique,
    host_id uuid references users(id) on delete set null,
    game text,
    duration int not null default 120 check (duration > 0),
    status text not null default 'waiting' check (status in ('waiting', 'in_progress', 'finished')),
    created_at timestamp not null default now()
);

-- Players inside a room
create table if not exists room_players (
    id uuid primary key default gen_random_uuid(),
    room_id uuid not null references rooms(id) on delete cascade,
    user_id uuid not null references users(id) on delete cascade,
    is_ready boolean not null default false,
    score int not null default 0 check (score >= 0),
    joined_at timestamp not null default now(),
    unique (room_id, user_id)
);

-- Finished matches
create table if not exists matches (
    id uuid primary key default gen_random_uuid(),
    room_id uuid references rooms(id) on delete set null,
    game text not null,
    duration int not null check (duration > 0),
    winner_id uuid references users(id) on delete set null,
    ended_at timestamp not null default now()
);

-- Per-player match results
create table if not exists match_players (
    id uuid primary key default gen_random_uuid(),
    match_id uuid not null references matches(id) on delete cascade,
    user_id uuid references users(id) on delete set null,
    score int not null default 0 check (score >= 0),
    result text check (result in ('win', 'lose', 'draw')),
    unique (match_id, user_id)
);

-- Leaderboard
create table if not exists leaderboard (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references users(id) on delete cascade,
    game text not null,
    wins int not null default 0 check (wins >= 0),
    matches_played int not null default 0 check (matches_played >= 0),
    highest_score int not null default 0 check (highest_score >= 0),
    unique (user_id, game)
);

-- Accessibility settings
create table if not exists comfort_settings (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references users(id) on delete cascade,
    movement_sensitivity text not null default 'medium',
    game_pace text not null default 'normal',
    session_length int not null default 120 check (session_length > 0),
    control_mode text not null default 'full_gestures',
    audio_on boolean not null default true,
    voice_on boolean not null default false,
    auto_pause boolean not null default true,
    unique (user_id)
);

-- Indexes for speed
create index if not exists idx_rooms_code on rooms(code);
create index if not exists idx_room_players_room_id on room_players(room_id);
create index if not exists idx_room_players_user_id on room_players(user_id);
create index if not exists idx_matches_room_id on matches(room_id);
create index if not exists idx_leaderboard_game on leaderboard(game);
create index if not exists idx_leaderboard_user_id on leaderboard(user_id);

-- Optional: unique usernames
-- create unique index if not exists idx_users_name_unique on users(name);
