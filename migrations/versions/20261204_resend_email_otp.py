"""Use keyed, rate-limited OTP records for email verification and reset.

Revision ID: 20261204_resend_otp
Revises: 20261130_credentials, c18e9d72b6a1
"""
from alembic import op
import sqlalchemy as sa


revision = "20261204_resend_otp"
down_revision = ("20261130_credentials", "c18e9d72b6a1")
branch_labels = None
depends_on = None


def _columns(table_name):
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table_name)}


def _unique_constraints(table_name):
    return {
        constraint.get("name")
        for constraint in sa.inspect(op.get_bind()).get_unique_constraints(table_name)
    }


def _add_column_if_missing(table_name, column):
    if column.name not in _columns(table_name):
        op.add_column(table_name, column)


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    now_default = sa.text("CURRENT_TIMESTAMP")

    if not inspector.has_table("email_otps"):
        op.create_table(
            "email_otps",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("purpose", sa.String(length=30), nullable=False, server_default="signup"),
            sa.Column("otp_hash", sa.String(length=64)),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=now_default),
            sa.Column("last_sent_at", sa.DateTime(), nullable=False, server_default=now_default),
            sa.Column("generation_window_started_at", sa.DateTime(), nullable=False, server_default=now_default),
            sa.Column("generation_count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("verified_at", sa.DateTime()),
            sa.UniqueConstraint("email", "purpose", name="uq_email_otp_email_purpose"),
        )
    else:
        columns = _columns("email_otps")
        if "otp" in columns:
            op.execute(sa.text("DELETE FROM email_otps"))
            with op.batch_alter_table("email_otps") as batch:
                batch.drop_column("otp")

        _add_column_if_missing(
            "email_otps",
            sa.Column("purpose", sa.String(length=30), nullable=False, server_default="signup"),
        )
        _add_column_if_missing("email_otps", sa.Column("otp_hash", sa.String(length=64)))
        _add_column_if_missing(
            "email_otps",
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=now_default),
        )
        _add_column_if_missing(
            "email_otps",
            sa.Column("last_sent_at", sa.DateTime(), nullable=False, server_default=now_default),
        )
        _add_column_if_missing(
            "email_otps",
            sa.Column("generation_window_started_at", sa.DateTime(), nullable=False, server_default=now_default),
        )
        _add_column_if_missing(
            "email_otps",
            sa.Column("generation_count", sa.Integer(), nullable=False, server_default="1"),
        )
        _add_column_if_missing(
            "email_otps",
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        )
        _add_column_if_missing("email_otps", sa.Column("verified_at", sa.DateTime()))

        if "uq_email_otp_email_purpose" not in _unique_constraints("email_otps"):
            with op.batch_alter_table("email_otps") as batch:
                batch.create_unique_constraint(
                    "uq_email_otp_email_purpose",
                    ["email", "purpose"],
                )

    if sa.inspect(bind).has_table("users"):
        user_columns = _columns("users")
        removable = {"reset_code", "reset_code_expiry"}.intersection(user_columns)
        if removable:
            if "reset_code" in removable:
                op.execute(sa.text("UPDATE users SET reset_code = NULL WHERE reset_code IS NOT NULL"))
            with op.batch_alter_table("users") as batch:
                for column_name in sorted(removable):
                    batch.drop_column(column_name)


def downgrade():
    if sa.inspect(op.get_bind()).has_table("email_otps"):
        columns = _columns("email_otps")
        with op.batch_alter_table("email_otps") as batch:
            if "uq_email_otp_email_purpose" in _unique_constraints("email_otps"):
                batch.drop_constraint("uq_email_otp_email_purpose", type_="unique")
            for column_name in (
                "verified_at",
                "attempts",
                "generation_count",
                "generation_window_started_at",
                "last_sent_at",
                "created_at",
                "otp_hash",
                "purpose",
            ):
                if column_name in columns:
                    batch.drop_column(column_name)
            if "otp" not in columns:
                batch.add_column(sa.Column("otp", sa.String(length=6), nullable=True))

    if sa.inspect(op.get_bind()).has_table("users"):
        user_columns = _columns("users")
        with op.batch_alter_table("users") as batch:
            if "reset_code" not in user_columns:
                batch.add_column(sa.Column("reset_code", sa.String(length=6)))
            if "reset_code_expiry" not in user_columns:
                batch.add_column(sa.Column("reset_code_expiry", sa.DateTime()))
