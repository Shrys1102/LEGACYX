"""Add M8 Auth, RBAC token revocation, repair proposer tracking, and hash-chained audit ledger.

Revision ID: 0007_m8_audit_auth_traceability
Revises: 0006_self_healing_dependencies
Create Date: 2026-12-03 16:00:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0007_m8_audit_auth_traceability"
down_revision: Union[str, None] = "0006_self_healing_dependencies"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "auth_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("token_type", sa.String(length=16), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoke_reason", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_auth_tokens_user_id", "auth_tokens", ["user_id"], unique=False)
    op.create_index("ix_auth_tokens_jti", "auth_tokens", ["jti"], unique=True)
    op.create_index("ix_auth_tokens_token_hash", "auth_tokens", ["token_hash"], unique=False)

    op.add_column("repair_proposals", sa.Column("proposed_by_actor_id", sa.String(length=64), nullable=True))

    op.add_column(
        "audit_events",
        sa.Column("sequence_number", sa.BigInteger(), nullable=False, server_default="1"),
    )
    op.add_column("audit_events", sa.Column("actor_role", sa.String(length=50), nullable=True))
    op.add_column("audit_events", sa.Column("migration_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("audit_events", sa.Column("version_tag", sa.String(length=32), nullable=True))
    op.add_column(
        "audit_events",
        sa.Column("outcome", sa.String(length=32), nullable=False, server_default="SUCCESS"),
    )
    op.add_column("audit_events", sa.Column("correlation_id", sa.String(length=64), nullable=True))
    op.add_column(
        "audit_events",
        sa.Column(
            "artifact_hashes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "audit_events",
        sa.Column("previous_event_hash", sa.String(length=64), nullable=False, server_default="0" * 64),
    )
    op.add_column(
        "audit_events",
        sa.Column("event_hash", sa.String(length=64), nullable=False, server_default=""),
    )
    op.create_index("ix_audit_events_sequence", "audit_events", ["sequence_number"], unique=False)
    op.create_index("ix_audit_events_migration_id", "audit_events", ["migration_id"], unique=False)
    op.create_index("ix_audit_events_correlation_id", "audit_events", ["correlation_id"], unique=False)
    op.create_index("ix_audit_events_event_hash", "audit_events", ["event_hash"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_audit_events_event_hash", table_name="audit_events")
    op.drop_index("ix_audit_events_correlation_id", table_name="audit_events")
    op.drop_index("ix_audit_events_migration_id", table_name="audit_events")
    op.drop_index("ix_audit_events_sequence", table_name="audit_events")
    op.drop_column("audit_events", "event_hash")
    op.drop_column("audit_events", "previous_event_hash")
    op.drop_column("audit_events", "artifact_hashes")
    op.drop_column("audit_events", "correlation_id")
    op.drop_column("audit_events", "outcome")
    op.drop_column("audit_events", "version_tag")
    op.drop_column("audit_events", "migration_id")
    op.drop_column("audit_events", "actor_role")
    op.drop_column("audit_events", "sequence_number")

    op.drop_column("repair_proposals", "proposed_by_actor_id")

    op.drop_index("ix_auth_tokens_token_hash", table_name="auth_tokens")
    op.drop_index("ix_auth_tokens_jti", table_name="auth_tokens")
    op.drop_index("ix_auth_tokens_user_id", table_name="auth_tokens")
    op.drop_table("auth_tokens")

    op.drop_column("users", "last_login_at")
    op.drop_column("users", "password_hash")
