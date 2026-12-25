"""Product events (analytics) and audit logs (who did what).

Both take a connection, so call them inside the same transaction as the change they describe:

    async with pool.acquire() as conn, conn.transaction():
        ...  # create the user
        await record_event(conn, "user.registered", user_id=user_id)
"""

from typing import Any
from uuid import UUID

import asyncpg


async def record_event(
    conn: asyncpg.Connection,
    name: str,
    *,
    user_id: UUID | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    properties: dict[str, Any] | None = None,
) -> None:
    await conn.execute(
        "INSERT INTO events (name, user_id, entity_type, entity_id, properties) "
        "VALUES ($1, $2, $3, $4, $5)",
        name, user_id, entity_type, entity_id, properties or {},
    )


async def write_audit(
    conn: asyncpg.Connection,
    action: str,
    *,
    actor_id: UUID | None = None,  # None = the system itself
    entity_type: str | None = None,
    entity_id: str | None = None,
    ip: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Never put passwords, tokens or one-time codes in details: rows cannot be edited."""
    await conn.execute(
        "INSERT INTO audit_logs (action, actor_id, entity_type, entity_id, ip, details) "
        "VALUES ($1, $2, $3, $4, $5, $6)",
        action, actor_id, entity_type, entity_id, ip, details or {},
    )
