# Launcher Flow Implementation Plan

## Home Screen
- Show: Play Solo, Play With Friends, Leaderboard

## Play Solo
- Choose game
- Start immediately

## Play With Friends
- Create Room: Generates code, host waits in lobby
- Join Room: Enter code, join lobby
- Lobby: Show code, players, game, duration, ready status
- Start match when all ready

## Leaderboard
- Show player stats and per-game leaderboard

## Multiplayer Match Logic
- Fixed timer
- Both scores visible and update in real time
- Leaderboard and winner at end

## Supabase
- All multiplayer and leaderboard data stored and updated in Supabase
- Use real-time subscriptions for lobby, scores, and leaderboard
