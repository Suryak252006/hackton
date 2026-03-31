# Supabase Schema for FacePlay

## Tables

### users
- id (uuid, primary key)
- name (text)
- wins (int)
- matches_played (int)
- highest_score (int)

### rooms
- id (uuid, primary key)
- code (text, unique)
- host_id (uuid, foreign key to users)
- players (jsonb)
- game (text)
- duration (int)
- ready_status (jsonb)
- created_at (timestamp)

### matches
- id (uuid, primary key)
- room_id (uuid, foreign key to rooms)
- player_scores (jsonb)
- timer (int)
- winner_id (uuid, foreign key to users)
- ended_at (timestamp)

### leaderboard
- id (uuid, primary key)
- user_id (uuid, foreign key to users)
- game (text)
- wins (int)
- matches_played (int)
- highest_score (int)

### teams
- id (uuid, primary key)
- name (text)
- owner_id (uuid, foreign key to users)

### team_members
- id (uuid, primary key)
- team_id (uuid, foreign key to teams)
- user_id (uuid, foreign key to users)
