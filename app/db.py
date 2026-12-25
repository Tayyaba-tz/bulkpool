import json
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg


def clean_dsn(url: str) -> str:
    """Drop libpq-only options (Neon adds channel_binding) that asyncpg does not understand."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "channel_binding"]
    return urlunsplit(parts._replace(query=urlencode(query)))


async def _init_connection(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


async def create_pool(url: str) -> asyncpg.Pool:
    # min_size=0: the API still starts (and /health reports it) when the database is down.
    # statement_cache_size=0: required behind transaction poolers (Supabase, Neon).
    return await asyncpg.create_pool(
        clean_dsn(url),
        min_size=0,
        max_size=5,
        timeout=5,
        command_timeout=10,
        statement_cache_size=0,
        init=_init_connection,
    )
