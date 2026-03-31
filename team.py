"""Supabase-backed multiplayer room helpers for FacePlay."""

from __future__ import annotations

import random
import string
from typing import Dict, List, Optional

from supabase_client import get_supabase


ROOMS_TABLE = "rooms"
ROOM_PLAYERS_TABLE = "room_players"
USERS_TABLE = "users"
LEADERBOARD_TABLE = "leaderboard"

GAME_DEFAULT = "flappy"
DURATION_DEFAULT = 120


def _client():
    return get_supabase()


def _data(response):
    return response.data if hasattr(response, "data") else response


def _single_row(rows):
    if not rows:
        return None
    return rows[0]


def ensure_user(name: str) -> Dict:
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Please enter your name.")

    supabase = _client()
    existing = _data(
        supabase.table(USERS_TABLE).select("*").eq("name", clean_name).limit(1).execute()
    )
    if existing:
        return existing[0]

    created = _data(
        supabase.table(USERS_TABLE).insert({"name": clean_name}).execute()
    )
    return created[0]


def _generate_room_code(length: int = 6) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(random.choices(alphabet, k=length))


def _get_room_by_code(code: str) -> Optional[Dict]:
    supabase = _client()
    rows = _data(
        supabase.table(ROOMS_TABLE).select("*").eq("code", code.upper()).limit(1).execute()
    )
    return _single_row(rows)


def create_room(host_user_id: str, game: str = GAME_DEFAULT, duration: int = DURATION_DEFAULT) -> Dict:
    supabase = _client()

    room = None
    for _ in range(10):
        code = _generate_room_code()
        if not _get_room_by_code(code):
            room_rows = _data(
                supabase.table(ROOMS_TABLE)
                .insert(
                    {
                        "code": code,
                        "host_id": host_user_id,
                        "game": game,
                        "duration": duration,
                        "status": "waiting",
                    }
                )
                .execute()
            )
            room = room_rows[0]
            break

    if room is None:
        raise RuntimeError("Unable to generate a unique room code. Please try again.")

    add_player_to_room(room["id"], host_user_id)
    set_player_ready(room["code"], host_user_id, True)
    return get_room_snapshot(room["code"])


def add_player_to_room(room_id: str, user_id: str) -> Dict:
    supabase = _client()
    existing = _data(
        supabase.table(ROOM_PLAYERS_TABLE)
        .select("*")
        .eq("room_id", room_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if existing:
        return existing[0]

    rows = _data(
        supabase.table(ROOM_PLAYERS_TABLE)
        .insert({"room_id": room_id, "user_id": user_id, "is_ready": False, "score": 0})
        .execute()
    )
    return rows[0]


def join_room(code: str, user_id: str) -> Dict:
    room = _get_room_by_code(code)
    if room is None:
        raise ValueError("Room code not found.")
    if room["status"] != "waiting":
        raise ValueError("This room is not accepting new players right now.")

    add_player_to_room(room["id"], user_id)
    return get_room_snapshot(room["code"])


def set_player_ready(code: str, user_id: str, is_ready: bool) -> None:
    room = _get_room_by_code(code)
    if room is None:
        raise ValueError("Room code not found.")

    _client().table(ROOM_PLAYERS_TABLE).update({"is_ready": is_ready}).eq(
        "room_id", room["id"]
    ).eq("user_id", user_id).execute()


def update_room_settings(code: str, host_user_id: str, game: Optional[str] = None, duration: Optional[int] = None) -> Dict:
    room = _get_room_by_code(code)
    if room is None:
        raise ValueError("Room code not found.")
    if room["host_id"] != host_user_id:
        raise ValueError("Only the host can change room settings.")

    payload = {}
    if game is not None:
        payload["game"] = game
    if duration is not None:
        payload["duration"] = max(30, int(duration))

    if payload:
        _client().table(ROOMS_TABLE).update(payload).eq("id", room["id"]).execute()

    return get_room_snapshot(room["code"])


def leave_room(code: str, user_id: str) -> None:
    room = _get_room_by_code(code)
    if room is None:
        return

    supabase = _client()
    supabase.table(ROOM_PLAYERS_TABLE).delete().eq("room_id", room["id"]).eq("user_id", user_id).execute()

    remaining_rows = _data(
        supabase.table(ROOM_PLAYERS_TABLE)
        .select("*")
        .eq("room_id", room["id"])
        .order("joined_at")
        .execute()
    )

    if not remaining_rows:
        supabase.table(ROOMS_TABLE).delete().eq("id", room["id"]).execute()
        return

    if room["host_id"] == user_id:
        next_host_id = remaining_rows[0]["user_id"]
        supabase.table(ROOMS_TABLE).update({"host_id": next_host_id, "status": "waiting"}).eq(
            "id", room["id"]
        ).execute()


def start_room(code: str, host_user_id: str) -> Dict:
    snapshot = get_room_snapshot(code)
    room = snapshot["room"]
    if room["host_id"] != host_user_id:
        raise ValueError("Only the host can start the room.")
    if len(snapshot["players"]) < 2:
        raise ValueError("At least two players are required to start.")
    if not all(player["is_ready"] for player in snapshot["players"]):
        raise ValueError("All players must be ready first.")

    _client().table(ROOMS_TABLE).update({"status": "in_progress"}).eq("id", room["id"]).execute()
    return get_room_snapshot(code)


def reset_room_after_match(code: str, host_user_id: str) -> Dict:
    snapshot = get_room_snapshot(code)
    room = snapshot["room"]
    if room["host_id"] != host_user_id:
        return snapshot

    _client().table(ROOMS_TABLE).update({"status": "waiting"}).eq("id", room["id"]).execute()
    _client().table(ROOM_PLAYERS_TABLE).update({"is_ready": False, "score": 0}).eq(
        "room_id", room["id"]
    ).execute()
    set_player_ready(code, host_user_id, True)
    return get_room_snapshot(code)


def get_room_snapshot(code: str) -> Dict:
    room = _get_room_by_code(code)
    if room is None:
        raise ValueError("Room code not found.")

    supabase = _client()
    player_rows = _data(
        supabase.table(ROOM_PLAYERS_TABLE)
        .select("*")
        .eq("room_id", room["id"])
        .order("joined_at")
        .execute()
    )
    user_ids = [row["user_id"] for row in player_rows]
    users_by_id = {}
    if user_ids:
        users = _data(supabase.table(USERS_TABLE).select("*").in_("id", user_ids).execute())
        users_by_id = {user["id"]: user for user in users}

    players: List[Dict] = []
    for row in player_rows:
        user = users_by_id.get(row["user_id"], {})
        players.append(
            {
                "id": row["id"],
                "user_id": row["user_id"],
                "name": user.get("name", "Unknown Player"),
                "is_ready": bool(row.get("is_ready")),
                "score": row.get("score", 0),
                "joined_at": row.get("joined_at"),
            }
        )

    return {"room": room, "players": players}


def get_leaderboard(limit: int = 10) -> List[Dict]:
    supabase = _client()
    rows = _data(
        supabase.table(LEADERBOARD_TABLE)
        .select("*")
        .order("wins", desc=True)
        .order("highest_score", desc=True)
        .limit(limit)
        .execute()
    )
    if not rows:
        return []

    user_ids = [row["user_id"] for row in rows]
    users = _data(supabase.table(USERS_TABLE).select("id,name").in_("id", user_ids).execute())
    users_by_id = {user["id"]: user["name"] for user in users}

    return [
        {
            "player_name": users_by_id.get(row["user_id"], "Unknown Player"),
            "game": row["game"],
            "wins": row["wins"],
            "matches_played": row["matches_played"],
            "highest_score": row["highest_score"],
        }
        for row in rows
    ]
