"""Add coding bootcamp models

Revision ID: 9f4c2d1e8a20
Revises: 41d1d02aa52e
Create Date: 2026-11-26
"""
from alembic import op
import sqlalchemy as sa


revision = "9f4c2d1e8a20"
down_revision = "41d1d02aa52e"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("bootcamps"):
        op.create_table(
            "bootcamps",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("slug", sa.String(length=200), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("curriculum", sa.JSON(), nullable=True),
            sa.Column("start_date", sa.Date(), nullable=True),
            sa.Column("end_date", sa.Date(), nullable=True),
            sa.Column("registration_start_date", sa.DateTime(timezone=True), nullable=True),
            sa.Column("registration_end_date", sa.DateTime(timezone=True), nullable=True),
            sa.Column("meeting_link", sa.String(length=500), nullable=True),
            sa.Column("whatsapp_group_link", sa.String(length=500), nullable=True),
            sa.Column("max_participants", sa.Integer(), nullable=True),
            sa.Column("certificate_enabled", sa.Boolean(), nullable=False),
            sa.Column("registration_open", sa.Boolean(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("slug"),
        )
        op.create_index("ix_bootcamps_slug", "bootcamps", ["slug"], unique=True)
    else:
        bootcamp_columns = {column["name"] for column in sa.inspect(bind).get_columns("bootcamps")}
        if "registration_open" not in bootcamp_columns:
            op.add_column(
                "bootcamps",
                sa.Column("registration_open", sa.Boolean(), nullable=False, server_default=sa.true()),
            )
            op.alter_column("bootcamps", "registration_open", server_default=None)

    if not inspector.has_table("bootcamp_registrations"):
        op.create_table(
            "bootcamp_registrations",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("bootcamp_id", sa.Integer(), nullable=False),
            sa.Column("registration_number", sa.String(length=40), nullable=False),
            sa.Column("full_name", sa.String(length=150), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("phone", sa.String(length=20), nullable=False),
            sa.Column("age_group", sa.String(length=50), nullable=False),
            sa.Column("city", sa.String(length=100), nullable=True),
            sa.Column("state", sa.String(length=100), nullable=True),
            sa.Column("education_level", sa.String(length=100), nullable=False),
            sa.Column("institution_name", sa.String(length=200), nullable=True),
            sa.Column("course", sa.String(length=150), nullable=True),
            sa.Column("year_of_study", sa.String(length=50), nullable=True),
            sa.Column("coding_experience", sa.String(length=50), nullable=True),
            sa.Column("interested_area", sa.String(length=100), nullable=True),
            sa.Column("motivation", sa.Text(), nullable=True),
            sa.Column("referral_source", sa.String(length=100), nullable=True),
            sa.Column("referral_code", sa.String(length=100), nullable=True),
            sa.Column("terms_accepted", sa.Boolean(), nullable=False),
            sa.Column("marketing_consent", sa.Boolean(), nullable=False),
            sa.Column("utm_source", sa.String(length=100), nullable=True),
            sa.Column("utm_medium", sa.String(length=100), nullable=True),
            sa.Column("utm_campaign", sa.String(length=100), nullable=True),
            sa.Column("utm_content", sa.String(length=100), nullable=True),
            sa.Column("registration_status", sa.String(length=30), nullable=False),
            sa.Column("attendance_status", sa.String(length=30), nullable=False),
            sa.Column("email_sent", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["bootcamp_id"], ["bootcamps.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("bootcamp_id", "email", name="uq_bootcamp_registration_email"),
            sa.UniqueConstraint("bootcamp_id", "phone", name="uq_bootcamp_registration_phone"),
            sa.UniqueConstraint("registration_number"),
        )
        op.create_index("ix_bootcamp_registrations_email", "bootcamp_registrations", ["email"])
        op.create_index("ix_bootcamp_registrations_phone", "bootcamp_registrations", ["phone"])
        op.create_index("ix_bootcamp_registrations_registration_number", "bootcamp_registrations", ["registration_number"], unique=True)
        op.create_index("ix_bootcamp_registration_status", "bootcamp_registrations", ["bootcamp_id", "registration_status"])
        op.create_index("ix_bootcamp_registration_created", "bootcamp_registrations", ["bootcamp_id", "created_at"])

    bootcamps = sa.table(
        "bootcamps",
        sa.column("title", sa.String()),
        sa.column("slug", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("curriculum", sa.JSON()),
        sa.column("start_date", sa.Date()),
        sa.column("end_date", sa.Date()),
        sa.column("certificate_enabled", sa.Boolean()),
        sa.column("registration_open", sa.Boolean()),
        sa.column("is_active", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    existing_slug = bind.execute(
        sa.text("SELECT 1 FROM bootcamps WHERE slug = :slug"),
        {"slug": "free-7-days-coding-bootcamp"},
    ).first()
    if not existing_slug:
        op.bulk_insert(bootcamps, [{
        "title": "Free 7 Days Coding Bootcamp",
        "slug": "free-7-days-coding-bootcamp",
        "description": "Learn coding fundamentals through seven practical, beginner-friendly online sessions.",
        "curriculum": [
            {"day": 1, "title": "HTML Fundamentals"},
            {"day": 2, "title": "CSS and Responsive Design"},
            {"day": 3, "title": "JavaScript Basics"},
            {"day": 4, "title": "Python Fundamentals"},
            {"day": 5, "title": "Practical Coding Exercises"},
            {"day": 6, "title": "Mini Project Development"},
            {"day": 7, "title": "Career Guidance"},
        ],
        "start_date": __import__("datetime").date(2026, 12, 9),
        "end_date": __import__("datetime").date(2026, 12, 15),
        "certificate_enabled": True,
        "registration_open": True,
        "is_active": True,
        "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        "updated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        }])


def downgrade():
    op.drop_table("bootcamp_registrations")
    op.drop_table("bootcamps")
