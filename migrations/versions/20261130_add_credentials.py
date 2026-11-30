"""add generic verifiable credentials

Revision ID: 20261130_credentials
Revises: c63fc29bf0f9
"""
from alembic import op
import sqlalchemy as sa


revision = "20261130_credentials"
down_revision = "c63fc29bf0f9"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "credentials",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("credential_type", sa.String(length=30), nullable=False, server_default="certificate"),
        sa.Column("credential_number", sa.String(length=60), nullable=False, unique=True),
        sa.Column("verification_token", sa.String(length=100), nullable=False, unique=True),
        sa.Column("holder_name", sa.String(length=150), nullable=False),
        sa.Column("holder_email", sa.String(length=150)),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("organization", sa.String(length=200), nullable=False, server_default="Educational Society"),
        sa.Column("start_date", sa.Date()),
        sa.Column("end_date", sa.Date()),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="verified"),
        sa.Column("extra_details", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
    )


def downgrade():
    op.drop_table("credentials")
