"""Supabase client bootstrap helpers for FacePlay."""

import os

from dotenv import load_dotenv

try:
    from supabase import Client, create_client
except ImportError:  # pragma: no cover - handled at runtime in app UI
    Client = None
    create_client = None


load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "").strip()

_supabase = None


def get_supabase():
    """Return a cached Supabase client or raise a helpful setup error."""
    global _supabase

    if _supabase is not None:
        return _supabase

    if create_client is None:
        raise RuntimeError(
            "The `supabase` package is not installed. Add it to your environment "
            "with `pip install supabase python-dotenv`."
        )

    if not SUPABASE_URL or not SUPABASE_KEY:
        raise RuntimeError(
            "Supabase is not configured. Set `SUPABASE_URL` and `SUPABASE_KEY` "
            "in your environment or `.env` file."
        )

    _supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
    return _supabase


def is_supabase_configured():
    """Quick check used by the launcher before opening multiplayer screens."""
    return bool(SUPABASE_URL and SUPABASE_KEY and create_client is not None)
