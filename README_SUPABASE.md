# Supabase Integration for FacePlay

## Setup
1. Create a Supabase project at https://supabase.com/
2. Add tables as described in supabase_schema.md
3. Get your Supabase URL and anon/public key from the project settings.
4. Set environment variables `SUPABASE_URL` and `SUPABASE_KEY` in your system or `.env` file.
5. Install the Python client: `pip install supabase`

## Usage
- All multiplayer and leaderboard data is stored and updated in Supabase.
- Use `supabase_client.py` to access the client in your code.
