"""isolate guest chat sessions with hashed browser tokens

Revision ID: c7a91d4e2b60
Revises: f2a8c6d91e43
Create Date: 2026-12-16
"""
from alembic import op
import sqlalchemy as sa


revision = "c7a91d4e2b60"
down_revision = "f2a8c6d91e43"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "chat_sessions",
        sa.Column("guest_token_hash", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "uq_chat_sessions_guest_token_hash",
        "chat_sessions",
        ["guest_token_hash"],
        unique=True,
        postgresql_where=sa.text("guest_token_hash IS NOT NULL"),
        sqlite_where=sa.text("guest_token_hash IS NOT NULL"),
    )


def downgrade():
    op.drop_index(
        "uq_chat_sessions_guest_token_hash",
        table_name="chat_sessions",
    )
    op.drop_column("chat_sessions", "guest_token_hash")
