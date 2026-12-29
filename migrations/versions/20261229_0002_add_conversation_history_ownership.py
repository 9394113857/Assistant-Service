"""add conversation history metadata and guest ownership

Revision ID: 20261229_0002
Revises: 20261228_0001
Create Date: 2026-12-29
"""
from alembic import op
import sqlalchemy as sa
from uuid import uuid4

revision = "20261229_0002"
down_revision = "20261228_0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "guest_conversation_owners",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_guest_conversation_owners_token_hash", "guest_conversation_owners", ["token_hash"], unique=True)
    op.add_column("chat_sessions", sa.Column("title", sa.String(length=120), nullable=True))
    op.add_column("chat_sessions", sa.Column("updated_at", sa.DateTime(), nullable=True))
    op.add_column("chat_sessions", sa.Column("archived_at", sa.DateTime(), nullable=True))
    op.add_column("chat_sessions", sa.Column("deleted_at", sa.DateTime(), nullable=True))
    op.add_column("chat_sessions", sa.Column("guest_owner_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_chat_sessions_guest_owner_id_guest_conversation_owners",
        "chat_sessions", "guest_conversation_owners", ["guest_owner_id"], ["id"],
        ondelete="SET NULL",
    )
    bind = op.get_bind()
    bind.execute(sa.text(
        "UPDATE chat_sessions SET updated_at = COALESCE(created_at, CURRENT_TIMESTAMP) "
        "WHERE updated_at IS NULL"
    ))
    # Authenticated legacy sessions are safe to expose in history because
    # ownership comes from their existing user_id. Legacy guest rows remain
    # unowned and therefore stay excluded until a secure guest credential exists.
    legacy_authenticated = bind.execute(sa.text(
        "SELECT id FROM chat_sessions WHERE user_id IS NOT NULL AND conversation_id IS NULL"
    )).fetchall()
    for row in legacy_authenticated:
        bind.execute(
            sa.text("UPDATE chat_sessions SET conversation_id = :conversation_id WHERE id = :id"),
            {"conversation_id": str(uuid4()), "id": row.id},
        )
    legacy_titles = bind.execute(sa.text("""
        SELECT s.id, (
            SELECT m.message FROM chat_messages m
            WHERE m.session_id = s.id AND m.role = 'user'
            ORDER BY m.created_at ASC, m.id ASC
            LIMIT 1
        ) AS first_message
        FROM chat_sessions s
        WHERE s.user_id IS NOT NULL AND s.title IS NULL
    """)).fetchall()
    for row in legacy_titles:
        if row.first_message:
            first_line = next(
                (line.strip() for line in row.first_message.splitlines() if line.strip()),
                "New conversation",
            )
            title = first_line[:117] + "..." if len(first_line) > 120 else first_line
            bind.execute(
                sa.text("UPDATE chat_sessions SET title = :title WHERE id = :id"),
                {"title": title, "id": row.id},
            )
    op.alter_column("chat_sessions", "updated_at", nullable=False)
    op.create_index("ix_chat_sessions_user_updated", "chat_sessions", ["user_id", "updated_at", "id"])
    op.create_index("ix_chat_sessions_guest_owner_updated", "chat_sessions", ["guest_owner_id", "updated_at", "id"])
    op.create_index("ix_chat_messages_session_created_id", "chat_messages", ["session_id", "created_at", "id"])


def downgrade():
    op.drop_index("ix_chat_messages_session_created_id", table_name="chat_messages")
    op.drop_index("ix_chat_sessions_guest_owner_updated", table_name="chat_sessions")
    op.drop_index("ix_chat_sessions_user_updated", table_name="chat_sessions")
    op.drop_constraint("fk_chat_sessions_guest_owner_id_guest_conversation_owners", "chat_sessions", type_="foreignkey")
    op.drop_column("chat_sessions", "guest_owner_id")
    op.drop_column("chat_sessions", "deleted_at")
    op.drop_column("chat_sessions", "archived_at")
    op.drop_column("chat_sessions", "updated_at")
    op.drop_column("chat_sessions", "title")
    op.drop_index("ix_guest_conversation_owners_token_hash", table_name="guest_conversation_owners")
    op.drop_table("guest_conversation_owners")
