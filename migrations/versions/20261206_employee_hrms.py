"""Add employee HR portal tables.

Revision ID: 20261206_employee_hrms
Revises: 20261204_resend_otp
"""
from alembic import op
import sqlalchemy as sa


revision = "20261206_employee_hrms"
down_revision = "20261204_resend_otp"
branch_labels = None
depends_on = None


HR_TABLES = {
    "hr_departments",
    "employee_profiles",
    "employee_attendance",
    "attendance_corrections",
    "leave_types",
    "employee_leave_balances",
    "employee_leave_requests",
    "employee_tickets",
    "employee_ticket_messages",
    "employee_notifications",
    "company_holidays",
    "hr_announcements",
    "employee_activation_tokens",
    "employee_login_throttles",
    "revoked_access_tokens",
    "hr_audit_logs",
}


def upgrade():
    existing_tables = HR_TABLES.intersection(sa.inspect(op.get_bind()).get_table_names())
    if existing_tables:
        if existing_tables != HR_TABLES:
            raise RuntimeError("Partial HR schema detected; inspect the database before migrating")
        return

    op.create_table(
        "hr_departments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=100), nullable=False, unique=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "employee_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey("hr_departments.id")),
        sa.Column("employment_type", sa.String(length=30), nullable=False),
        sa.Column("designation", sa.String(length=120), nullable=False),
        sa.Column("personal_email", sa.String(length=255)),
        sa.Column("phone", sa.String(length=30)),
        sa.Column("joining_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date()),
        sa.Column("manager_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("work_mode", sa.String(length=30), nullable=False, server_default="remote"),
        sa.Column("working_hours", sa.Numeric(precision=4, scale=2), nullable=False, server_default="8"),
        sa.Column("monthly_compensation", sa.Numeric(precision=12, scale=2)),
        sa.Column("payment_cycle", sa.String(length=30)),
        sa.Column("address", sa.Text()),
        sa.Column("emergency_contact", sa.String(length=100)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "employee_attendance",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attendance_date", sa.Date(), nullable=False),
        sa.Column("check_in_at", sa.DateTime(timezone=True)),
        sa.Column("check_out_at", sa.DateTime(timezone=True)),
        sa.Column("total_minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="present"),
        sa.Column("work_mode", sa.String(length=30), nullable=False, server_default="remote"),
        sa.Column("employee_remarks", sa.Text()),
        sa.Column("admin_remarks", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "attendance_date", name="uq_employee_attendance_date"),
        sa.CheckConstraint(
            "check_out_at IS NULL OR check_in_at IS NULL OR check_out_at >= check_in_at",
            name="ck_employee_attendance_checkout_after_checkin",
        ),
    )
    op.create_index("ix_employee_attendance_date", "employee_attendance", ["attendance_date"])
    op.create_table(
        "attendance_corrections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("attendance_id", sa.Integer(), sa.ForeignKey("employee_attendance.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("correction_type", sa.String(length=40), nullable=False),
        sa.Column("requested_check_in_at", sa.DateTime(timezone=True)),
        sa.Column("requested_check_out_at", sa.DateTime(timezone=True)),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("admin_remarks", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "leave_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=80), nullable=False, unique=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "employee_leave_balances",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("leave_type_id", sa.Integer(), sa.ForeignKey("leave_types.id"), nullable=False),
        sa.Column("entitled_days", sa.Numeric(precision=6, scale=2), nullable=False, server_default="0"),
        sa.Column("used_days", sa.Numeric(precision=6, scale=2), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "leave_type_id", name="uq_employee_leave_balance_type"),
    )
    op.create_table(
        "employee_leave_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("leave_type_id", sa.Integer(), sa.ForeignKey("leave_types.id"), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("half_day", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("requested_days", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("admin_remarks", sa.Text()),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_employee_leave_status", "employee_leave_requests", ["status"])
    op.create_table(
        "employee_tickets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_ref", sa.String(length=32), nullable=False, unique=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="open"),
        sa.Column("sensitive", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("assigned_to", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_employee_ticket_status", "employee_tickets", ["status"])
    op.create_table(
        "employee_ticket_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("employee_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "employee_notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("notification_type", sa.String(length=40), nullable=False, server_default="account"),
        sa.Column("action_url", sa.String(length=255)),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "company_holidays",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("holiday_date", sa.Date(), nullable=False, unique=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "hr_announcements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "employee_activation_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "revoked_access_tokens",
        sa.Column("jti", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "employee_login_throttles",
        sa.Column("identifier_hash", sa.String(length=64), primary_key=True),
        sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("blocked_until", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "hr_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("actor_role", sa.String(length=40)),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("target_type", sa.String(length=60), nullable=False),
        sa.Column("target_id", sa.String(length=64)),
        sa.Column("changes_json", sa.JSON()),
        sa.Column("request_id", sa.String(length=64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_hr_audit_created_at", "hr_audit_logs", ["created_at"])


def downgrade():
    op.drop_index("ix_hr_audit_created_at", table_name="hr_audit_logs")
    op.drop_table("hr_audit_logs")
    op.drop_table("employee_login_throttles")
    op.drop_table("revoked_access_tokens")
    op.drop_table("employee_activation_tokens")
    op.drop_table("hr_announcements")
    op.drop_table("company_holidays")
    op.drop_table("employee_notifications")
    op.drop_table("employee_ticket_messages")
    op.drop_index("ix_employee_ticket_status", table_name="employee_tickets")
    op.drop_table("employee_tickets")
    op.drop_index("ix_employee_leave_status", table_name="employee_leave_requests")
    op.drop_table("employee_leave_requests")
    op.drop_table("employee_leave_balances")
    op.drop_table("leave_types")
    op.drop_table("attendance_corrections")
    op.drop_index("ix_employee_attendance_date", table_name="employee_attendance")
    op.drop_table("employee_attendance")
    op.drop_table("employee_profiles")
    op.drop_table("hr_departments")
