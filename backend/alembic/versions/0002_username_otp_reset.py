"""Add username to users and create email_otps and password_reset_tokens tables

Revision ID: 0002_username_otp_reset
Revises: 0001_initial_schema
Create Date: 2026-12-27
"""

import re
from alembic import op
import sqlalchemy as sa

revision = "0002_username_otp_reset"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Add nullable username first so existing users can be backfilled safely
    op.add_column("users", sa.Column("username", sa.String(length=50), nullable=True))

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, email FROM users")).fetchall()
    used: set[str] = set()
    for user_id, email in rows:
        base = re.sub(r"[^a-z0-9_.-]+", "", (email or f"user{user_id}").split("@")[0].lower())
        if len(base) < 3:
            base = f"user_{user_id}"
        candidate = base[:42]
        if candidate in used:
            candidate = f"{candidate}_{user_id}"
        used.add(candidate)
        conn.execute(
            sa.text("UPDATE users SET username = :u WHERE id = :id"),
            {"u": candidate, "id": user_id},
        )

    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column("username", existing_type=sa.String(length=50), nullable=False)
        batch_op.create_index("ix_users_username", ["username"], unique=True)

    # 2. Email OTP table for pre-signup verification
    op.create_table(
        "email_otps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("code_hash", sa.String(length=128), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_email_otps_email", "email_otps", ["email"])

    # 3. Password reset tokens table
    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])
    op.create_index("ix_password_reset_tokens_token_hash", "password_reset_tokens", ["token_hash"], unique=True)


def downgrade() -> None:
    op.drop_table("password_reset_tokens")
    op.drop_table("email_otps")
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_index("ix_users_username")
        batch_op.drop_column("username")
