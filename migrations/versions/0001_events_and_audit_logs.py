"""events and audit logs"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # user_id / actor_id get no foreign key: history must survive account deletion.
    op.execute("""
        CREATE TABLE events (
            id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            name        text NOT NULL,
            user_id     uuid,
            entity_type text,
            entity_id   text,
            properties  jsonb NOT NULL DEFAULT '{}',
            created_at  timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX events_name_time ON events (name, created_at)")
    op.execute("CREATE INDEX events_user_time ON events (user_id, created_at)")
    op.execute("""
        CREATE TABLE audit_logs (
            id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            action      text NOT NULL,
            actor_id    uuid,
            entity_type text,
            entity_id   text,
            ip          inet,
            details     jsonb NOT NULL DEFAULT '{}',
            created_at  timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX audit_logs_entity ON audit_logs (entity_type, entity_id)")
    op.execute("""
        CREATE FUNCTION forbid_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only';
        END $$
    """)
    op.execute("""
        CREATE TRIGGER audit_logs_append_only
        BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_logs
        FOR EACH STATEMENT EXECUTE FUNCTION forbid_audit_change()
    """)


def downgrade() -> None:
    op.execute("DROP TABLE audit_logs")
    op.execute("DROP FUNCTION forbid_audit_change()")
    op.execute("DROP TABLE events")
