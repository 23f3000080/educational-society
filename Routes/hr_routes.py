import csv
import hashlib
import io
import secrets
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode, urljoin
from zoneinfo import ZoneInfo

from flask import Blueprint, Response, current_app, g, jsonify, request
from flask_security.utils import hash_password, verify_password
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from communication.email_sender import (
    EmailDeliveryError,
    send_employee_welcome_email,
    send_reset_code_email,
    send_password_reset_confirmation_email,
)
from models import (
    AttendanceCorrection,
    CompanyHoliday,
    EmployeeActivationToken,
    EmployeeAttendance,
    EmployeeLeaveBalance,
    EmployeeLeaveRequest,
    EmployeeLoginThrottle,
    EmployeeNotification,
    EmployeeProfile,
    EmployeeTicket,
    EmployeeTicketMessage,
    EmailOTP,
    HRAnnouncement,
    HRAuditLog,
    HRDepartment,
    LeaveType,
    Role,
    User,
    db,
)
from Routes.base_route import generate_jwt, revoke_access_token, roles_required, token_required
from services.otp import OTPDeliveryError, OTPRequestError, issue_email_otp, verify_email_otp_code


hr_bp = Blueprint("hr", __name__)
IST = ZoneInfo("Asia/Kolkata")
EMPLOYEE_ROLES = ("employee", "intern")
HR_ROLES = ("admin", "hr_admin")


def generate_employee_id():
    return f"EMPY{secrets.randbelow(10_000):04d}"


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _parse_date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _parse_datetime(value):
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _full_name(user):
    return " ".join(part for part in (user.first_name, user.last_name) if part).strip()


def _is_employee(user):
    return (
        any(role.name in EMPLOYEE_ROLES for role in user.roles)
        and EmployeeProfile.query.filter_by(user_id=user.id).first() is not None
    )


def _audit(actor, action, target_type, target_id, changes=None):
    role_names = sorted(role.name for role in actor.roles)
    db.session.add(
        HRAuditLog(
            actor_id=actor.id,
            actor_role=",".join(role_names),
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            changes_json=changes,
            request_id=request.headers.get("X-Request-ID"),
        )
    )


def _employee_json(user):
    profile = EmployeeProfile.query.filter_by(user_id=user.id).first()
    if not profile:
        return None
    department = HRDepartment.query.get(profile.department_id) if profile.department_id else None
    return {
        "id": user.id,
        "employee_id": user.user_id,
        "name": _full_name(user),
        "email": user.email,
        "role": next((role.name for role in user.roles if role.name in EMPLOYEE_ROLES), "employee"),
        "employment_type": profile.employment_type,
        "designation": profile.designation,
        "department": department.name if department else None,
        "department_id": profile.department_id,
        "personal_email": profile.personal_email,
        "phone": profile.phone,
        "joining_date": profile.joining_date.isoformat() if profile.joining_date else None,
        "end_date": profile.end_date.isoformat() if profile.end_date else None,
        "manager_id": profile.manager_id,
        "work_mode": profile.work_mode,
        "working_hours": float(profile.working_hours),
        "monthly_compensation": (
            float(profile.monthly_compensation) if profile.monthly_compensation is not None else None
        ),
        "payment_cycle": profile.payment_cycle,
        "address": profile.address,
        "emergency_contact": profile.emergency_contact,
        "active": bool(user.active),
    }


def _attendance_json(record):
    return {
        "id": record.id,
        "date": record.attendance_date.isoformat(),
        "check_in": record.check_in_at.isoformat() if record.check_in_at else None,
        "check_out": record.check_out_at.isoformat() if record.check_out_at else None,
        "total_minutes": record.total_minutes,
        "status": record.status,
        "work_mode": record.work_mode,
        "employee_remarks": record.employee_remarks,
    }


def _working_minutes(record, now=None):
    if not record or not record.check_in_at:
        return 0
    if record.check_out_at:
        return record.total_minutes
    now = now or datetime.now(timezone.utc)
    check_in = record.check_in_at
    if check_in.tzinfo is None:
        check_in = check_in.replace(tzinfo=timezone.utc)
    return max(0, int((now - check_in).total_seconds() // 60))


def _notify(user_id, title, message, notification_type, action_url=None):
    db.session.add(
        EmployeeNotification(
            user_id=user_id,
            title=title,
            message=message,
            notification_type=notification_type,
            action_url=action_url,
        )
    )


def _business_days(start, end):
    holidays = {
        row.holiday_date
        for row in CompanyHoliday.query.filter(
            CompanyHoliday.holiday_date >= start,
            CompanyHoliday.holiday_date <= end,
        ).all()
    }
    count = 0
    current = start
    while current <= end:
        if current.weekday() < 5 and current not in holidays:
            count += 1
        current += timedelta(days=1)
    return count


def _csv_safe(value):
    text = "" if value is None else str(value)
    if text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _attendance_csv(records):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("Employee ID", "Attendance date", "Check-in UTC", "Check-out UTC", "Total minutes", "Status", "Work mode"))
    for row in records:
        writer.writerow(
            _csv_safe(value)
            for value in (
                row.employee.user_id,
                row.attendance_date.isoformat(),
                row.check_in_at.isoformat() if row.check_in_at else "",
                row.check_out_at.isoformat() if row.check_out_at else "",
                row.total_minutes,
                row.status,
                row.work_mode,
            )
        )
    return output.getvalue()


def _employee_token(user):
    return generate_jwt(user)


@hr_bp.post("/api/employee/auth/login")
def employee_login():
    data = request.get_json(silent=True) or {}
    identifier = str(data.get("identifier", "")).strip()
    password = data.get("password")
    if not identifier or not isinstance(password, str):
        return jsonify({"error": "Invalid credentials"}), 400

    identifier_hash = hashlib.sha256(identifier.strip().lower().encode("utf-8")).hexdigest()
    now = _utcnow()
    throttle = EmployeeLoginThrottle.query.filter_by(identifier_hash=identifier_hash).with_for_update().first()
    if throttle and throttle.blocked_until:
        blocked_until = throttle.blocked_until.replace(tzinfo=None) if throttle.blocked_until.tzinfo else throttle.blocked_until
        if blocked_until > now:
            return jsonify({"error": "Too many failed attempts. Please try again later."}), 429
    if throttle and (now - throttle.window_started_at.replace(tzinfo=None)).total_seconds() >= 900:
        throttle.failed_attempts = 0
        throttle.window_started_at = now
        throttle.blocked_until = None

    if "@" in identifier:
        user = User.query.filter(func.lower(User.email) == identifier.lower()).first()
    else:
        user = User.query.filter(func.upper(User.user_id) == identifier.upper()).first()

    if not user or not _is_employee(user) or not user.active or not verify_password(password, user.password):
        if not throttle:
            throttle = EmployeeLoginThrottle(
                identifier_hash=identifier_hash,
                failed_attempts=0,
                window_started_at=now,
            )
            db.session.add(throttle)
        throttle.failed_attempts += 1
        if throttle.failed_attempts >= 5:
            throttle.blocked_until = now + timedelta(minutes=15)
        db.session.commit()
        if throttle.blocked_until:
            return jsonify({"error": "Too many failed attempts. Please try again later."}), 429
        return jsonify({"error": "Invalid credentials"}), 401
    if throttle:
        db.session.delete(throttle)
        db.session.commit()

    role = next(role.name for role in user.roles if role.name in EMPLOYEE_ROLES)
    return jsonify(
        {
            "token": _employee_token(user),
            "user": {
                "id": user.id,
                "name": _full_name(user),
                "email": user.email,
                "employee_id": user.user_id,
                "role": role,
            },
        }
    ), 200


@hr_bp.post("/api/employee/auth/forgot-password")
def employee_forgot_password():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()
    if not email or "@" not in email:
        return jsonify({"error": "A valid email is required"}), 400
    user = User.query.filter(func.lower(User.email) == email).first()
    if user and user.active and _is_employee(user):
        try:
            issue_email_otp(user.email, "employee_password_reset", send_reset_code_email)
        except OTPDeliveryError:
            current_app.logger.warning("Employee password reset email delivery failed")
            return jsonify({"error": "Unable to deliver the reset email. Please try again later."}), 503
        except OTPRequestError:
            pass
    return jsonify({"message": "If an active employee account exists, password reset instructions have been sent."}), 200


@hr_bp.post("/api/employee/auth/verify-reset-code")
def verify_employee_reset_code():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()
    code = data.get("code")
    user = User.query.filter(func.lower(User.email) == email).first()
    if (
        not user
        or not _is_employee(user)
        or not isinstance(code, str)
        or not verify_email_otp_code(email, code, "employee_password_reset")
    ):
        return jsonify({"error": "Invalid or expired reset code"}), 400
    return jsonify({"message": "Code verified. Proceed to reset password."}), 200


@hr_bp.post("/api/employee/auth/reset-password")
def reset_employee_password():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()
    password = data.get("new_password")
    if not isinstance(password, str) or len(password) < 10:
        return jsonify({"error": "Password must be at least 10 characters long"}), 400
    user = User.query.filter(func.lower(User.email) == email).first()
    proof = EmailOTP.query.filter_by(email=email, purpose="employee_password_reset").first()
    now = _utcnow()
    if (
        not user
        or not _is_employee(user)
        or not proof
        or not proof.verified_at
        or proof.expires_at <= now
    ):
        return jsonify({"error": "Verify a valid password reset code first"}), 400
    user.password = hash_password(password)
    user.fs_uniquifier = secrets.token_urlsafe(32)
    db.session.delete(proof)
    db.session.add(
        HRAuditLog(
            actor_id=user.id,
            actor_role="employee",
            action="employee.password_reset",
            target_type="employee",
            target_id=str(user.id),
        )
    )
    db.session.commit()
    try:
        send_password_reset_confirmation_email(user.email)
    except EmailDeliveryError:
        current_app.logger.warning("Employee password reset confirmation email delivery failed")
    return jsonify({"message": "Password reset successfully"}), 200


@hr_bp.post("/api/employee/auth/change-password")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def change_employee_password(current_user):
    data = request.get_json(silent=True) or {}
    current_password = data.get("current_password")
    new_password = data.get("new_password")
    if not isinstance(current_password, str) or not isinstance(new_password, str) or len(new_password) < 10:
        return jsonify({"error": "Current password and a new password of at least 10 characters are required"}), 400
    if not verify_password(current_password, current_user.password):
        return jsonify({"error": "Current password is incorrect"}), 400
    current_user.password = hash_password(new_password)
    current_user.fs_uniquifier = secrets.token_urlsafe(32)
    _audit(current_user, "employee.password_changed", "employee", current_user.id)
    db.session.commit()
    return jsonify({"message": "Password updated successfully", "token": generate_jwt(current_user)}), 200


@hr_bp.post("/api/employee/auth/logout")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def employee_logout(current_user):
    revoke_access_token(current_user, g.get("jwt_payload", {}))
    db.session.commit()
    return jsonify({"message": "Logout successful"}), 200


@hr_bp.post("/api/employee/auth/logout-all")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def employee_logout_all(current_user):
    current_user.fs_uniquifier = secrets.token_urlsafe(32)
    _audit(current_user, "employee.sessions_revoked", "employee", current_user.id)
    db.session.commit()
    return jsonify({"message": "All employee sessions have been revoked"}), 200


@hr_bp.post("/api/employee/auth/activate")
def activate_employee():
    data = request.get_json(silent=True) or {}
    token = data.get("token")
    password = data.get("password")
    if not isinstance(token, str) or not isinstance(password, str) or len(password) < 10:
        return jsonify({"error": "A valid activation token and password of at least 10 characters are required"}), 400

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    activation = EmployeeActivationToken.query.filter_by(token_hash=token_hash).first()
    now = _utcnow()
    if (
        not activation
        or activation.used_at
        or (activation.expires_at.replace(tzinfo=None) if activation.expires_at.tzinfo else activation.expires_at) <= now
    ):
        return jsonify({"error": "Activation link is invalid or expired"}), 400

    user = User.query.get(activation.user_id)
    if not user or not _is_employee(user):
        return jsonify({"error": "Activation link is invalid or expired"}), 400
    user.password = hash_password(password)
    user.active = True
    activation.used_at = now
    db.session.add(
        HRAuditLog(
            actor_id=user.id,
            actor_role="employee",
            action="employee.activated",
            target_type="employee",
            target_id=str(user.id),
        )
    )
    db.session.commit()
    return jsonify({"message": "Account activated. You can now sign in."}), 200


@hr_bp.post("/api/admin/hr/employees")
@token_required
@roles_required(*HR_ROLES)
def create_employee(current_user):
    data = request.get_json(silent=True) or {}
    required = ("full_name", "official_email", "designation", "employment_type", "joining_date")
    if any(not isinstance(data.get(field), str) or not data[field].strip() for field in required):
        return jsonify({"error": "Full name, official email, designation, employment type, and joining date are required"}), 400

    full_name = data["full_name"].strip()
    email = data["official_email"].strip().lower()
    joining_date = _parse_date(data["joining_date"])
    end_date = _parse_date(data.get("end_date")) if data.get("end_date") else None
    if not joining_date or (data.get("end_date") and not end_date) or (end_date and end_date < joining_date):
        return jsonify({"error": "Employment dates are invalid"}), 400
    employment_type = data["employment_type"].strip().lower()
    if employment_type not in {"full_time", "part_time", "intern", "contract", "freelancer"}:
        return jsonify({"error": "Employment type is invalid"}), 400
    if "@" not in email or len(email) > 150:
        return jsonify({"error": "A valid official email is required"}), 400
    try:
        working_hours = Decimal(str(data.get("working_hours", 8)))
        compensation = (
            Decimal(str(data["monthly_compensation"]))
            if data.get("monthly_compensation") not in (None, "")
            else None
        )
    except (InvalidOperation, ValueError, TypeError):
        return jsonify({"error": "Working hours and compensation must be numeric"}), 400
    if not working_hours.is_finite() or not Decimal("0") < working_hours <= Decimal("24"):
        return jsonify({"error": "working_hours must be greater than 0 and no more than 24"}), 400
    if compensation is not None and (not compensation.is_finite() or compensation < 0):
        return jsonify({"error": "monthly_compensation must be a non-negative number"}), 400
    work_mode = str(data.get("work_mode") or "remote").strip().lower()
    if work_mode not in {"remote", "hybrid", "onsite"}:
        return jsonify({"error": "Work mode is invalid"}), 400
    manager_id = data.get("manager_id") or None
    if manager_id is not None:
        try:
            manager_id = int(manager_id)
        except (ValueError, TypeError):
            return jsonify({"error": "manager_id must identify an employee"}), 400
        if not EmployeeProfile.query.filter_by(user_id=manager_id).first():
            return jsonify({"error": "Reporting manager was not found"}), 400
    if User.query.filter(func.lower(User.email) == email).first():
        return jsonify({"error": "An account already uses this email"}), 409

    department = None
    department_name = data.get("department")
    if department_name:
        department_name = str(department_name).strip()
        department = HRDepartment.query.filter(func.lower(HRDepartment.name) == department_name.lower()).first()
        if not department:
            department = HRDepartment(name=department_name)
            db.session.add(department)
            db.session.flush()

    role_name = "intern" if employment_type == "intern" else "employee"
    role = Role.query.filter_by(name=role_name).first()
    if not role:
        role = Role(name=role_name, description=f"{role_name.title()} portal access")
        db.session.add(role)
    db.session.commit()

    name_parts = full_name.split()
    first_name = name_parts[0]
    last_name = " ".join(name_parts[1:])
    generated_password = secrets.token_urlsafe(32)
    raw_activation_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_activation_token.encode("utf-8")).hexdigest()
    password_hash = hash_password(generated_password)
    user = None

    for _ in range(100):
        candidate = generate_employee_id()
        if User.query.filter_by(user_id=candidate).first():
            continue
        user = User(
            user_id=candidate,
            first_name=first_name,
            last_name=last_name,
            email=email,
            password=password_hash,
            fs_uniquifier=secrets.token_urlsafe(32),
            joining_date=datetime.combine(joining_date, time.min, tzinfo=timezone.utc),
            active=False,
        )
        user.roles.append(role)
        profile = EmployeeProfile(
            user=user,
            department=department,
            employment_type=employment_type,
            designation=data["designation"].strip(),
            personal_email=(data.get("personal_email") or "").strip().lower() or None,
            phone=(data.get("phone") or "").strip() or None,
            joining_date=joining_date,
            end_date=end_date,
            manager_id=manager_id,
            work_mode=work_mode,
            working_hours=working_hours,
            monthly_compensation=compensation,
            payment_cycle=(data.get("payment_cycle") or "").strip() or None,
            address=(data.get("address") or "").strip() or None,
            emergency_contact=(data.get("emergency_contact") or "").strip() or None,
        )
        db.session.add(user)
        db.session.add(profile)
        try:
            db.session.flush()
            db.session.add(
                EmployeeActivationToken(
                    user_id=user.id,
                    token_hash=token_hash,
                    expires_at=_utcnow() + timedelta(hours=24),
                )
            )
            _audit(current_user, "employee.created", "employee", user.id, {"employee_id": candidate})
            db.session.commit()
            break
        except IntegrityError:
            db.session.rollback()
            if User.query.filter(func.lower(User.email) == email).first():
                return jsonify({"error": "An account already uses this email"}), 409
            user = None
    if user is None:
        return jsonify({"error": "Could not allocate a unique employee ID; please retry"}), 503

    portal_url = current_app.config.get("EMPLOYEE_PORTAL_URL", "https://educationalsociety.in/employee/")
    activation_url = f"{urljoin(portal_url.rstrip('/') + '/', 'activate')}?{urlencode({'token': raw_activation_token})}"
    login_url = urljoin(portal_url.rstrip("/") + "/", "login")
    try:
        send_employee_welcome_email(
            email,
            full_name,
            user.user_id,
            data["designation"].strip(),
            joining_date.isoformat(),
            activation_url,
            login_url,
        )
    except EmailDeliveryError:
        current_app.logger.exception("Employee welcome email delivery failed for employee_id=%s", user.user_id)
        return jsonify({"error": "Employee account was created, but the welcome email could not be sent"}), 503

    return jsonify({"employee": _employee_json(user)}), 201


@hr_bp.get("/api/admin/hr/employees")
@token_required
@roles_required(*HR_ROLES)
def list_employees(current_user):
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 25, type=int), 1), 100)
    query = (
        User.query.join(EmployeeProfile, EmployeeProfile.user_id == User.id)
        .order_by(User.id.desc())
    )
    search = request.args.get("search", "").strip()
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            (User.user_id.ilike(pattern))
            | (User.email.ilike(pattern))
            | (User.first_name.ilike(pattern))
            | (User.last_name.ilike(pattern))
        )
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return jsonify(
        {
            "items": [_employee_json(user) for user in pagination.items],
            "page": pagination.page,
            "per_page": pagination.per_page,
            "total": pagination.total,
            "pages": pagination.pages,
        }
    ), 200


@hr_bp.get("/api/admin/hr/employees/<int:user_id>")
@token_required
@roles_required(*HR_ROLES)
def get_employee(current_user, user_id):
    user = User.query.get_or_404(user_id)
    employee = _employee_json(user)
    if not employee:
        return jsonify({"error": "Employee not found"}), 404
    return jsonify({"employee": employee}), 200


@hr_bp.patch("/api/admin/hr/employees/<int:user_id>")
@token_required
@roles_required(*HR_ROLES)
def update_employee(current_user, user_id):
    user = User.query.get_or_404(user_id)
    profile = EmployeeProfile.query.filter_by(user_id=user.id).first()
    if not profile:
        return jsonify({"error": "Employee not found"}), 404
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "A JSON object is required"}), 400
    permitted = {
        "active", "official_email", "designation", "employment_type", "work_mode",
        "payment_cycle", "personal_email", "phone", "address", "emergency_contact",
        "department", "joining_date", "end_date", "manager_id", "working_hours",
        "monthly_compensation",
    }
    if not data:
        return jsonify({"error": "At least one employee field is required"}), 400
    if set(data) - permitted:
        return jsonify({"error": "One or more employee fields cannot be updated"}), 400

    updates = {}
    if "active" in data:
        if not isinstance(data["active"], bool):
            return jsonify({"error": "active must be a boolean"}), 400
        updates["active"] = data["active"]

    if "official_email" in data:
        email = data["official_email"]
        if not isinstance(email, str):
            return jsonify({"error": "official_email must be a valid email address"}), 400
        email = email.strip().lower()
        if len(email) > 150 or "@" not in email or email.startswith("@") or email.endswith("@"):
            return jsonify({"error": "official_email must be a valid email address"}), 400
        duplicate = User.query.filter(
            func.lower(User.email) == email,
            User.id != user.id,
        ).first()
        if duplicate:
            return jsonify({"error": "An account already uses this email"}), 409
        updates["email"] = email

    if "designation" in data:
        designation = data["designation"]
        if not isinstance(designation, str) or not designation.strip() or len(designation.strip()) > 120:
            return jsonify({"error": "designation is required and must be 120 characters or fewer"}), 400
        updates["designation"] = designation.strip()

    if "employment_type" in data:
        employment_type = data["employment_type"]
        if not isinstance(employment_type, str) or employment_type not in {
            "full_time", "part_time", "intern", "contract", "freelancer",
        }:
            return jsonify({"error": "employment_type is invalid"}), 400
        updates["employment_type"] = employment_type

    if "work_mode" in data:
        work_mode = data["work_mode"]
        if not isinstance(work_mode, str) or work_mode not in {"remote", "hybrid", "onsite"}:
            return jsonify({"error": "work_mode is invalid"}), 400
        updates["work_mode"] = work_mode

    for field, max_length in (
        ("payment_cycle", 30),
        ("personal_email", 255),
        ("phone", 30),
        ("address", None),
        ("emergency_contact", 100),
    ):
        if field not in data:
            continue
        value = data[field]
        if value is not None and not isinstance(value, str):
            return jsonify({"error": f"{field} must be text"}), 400
        value = value.strip() or None if isinstance(value, str) else None
        if max_length and value and len(value) > max_length:
            return jsonify({"error": f"{field} must be {max_length} characters or fewer"}), 400
        if field == "personal_email" and value and (
            "@" not in value or value.startswith("@") or value.endswith("@")
        ):
            return jsonify({"error": "personal_email must be a valid email address"}), 400
        updates[field] = value

    joining_date = profile.joining_date
    if "joining_date" in data:
        joining_date = _parse_date(data["joining_date"])
        if not joining_date:
            return jsonify({"error": "joining_date must use YYYY-MM-DD"}), 400
        updates["joining_date"] = joining_date

    end_date = profile.end_date
    if "end_date" in data:
        end_date_value = data["end_date"]
        end_date = _parse_date(end_date_value) if end_date_value else None
        if end_date_value and not end_date:
            return jsonify({"error": "end_date must use YYYY-MM-DD"}), 400
        updates["end_date"] = end_date
    if end_date and end_date < joining_date:
        return jsonify({"error": "end_date cannot be before joining_date"}), 400

    if "manager_id" in data:
        manager_value = data["manager_id"]
        manager_id = None
        if manager_value not in (None, ""):
            if isinstance(manager_value, bool) or not str(manager_value).isdigit():
                return jsonify({"error": "manager_id must identify an employee"}), 400
            manager_id = int(manager_value)
            if manager_id == user.id:
                return jsonify({"error": "An employee cannot be their own manager"}), 400
            if not EmployeeProfile.query.filter_by(user_id=manager_id).first():
                return jsonify({"error": "Reporting manager was not found"}), 400
        updates["manager_id"] = manager_id

    if "working_hours" in data:
        try:
            working_hours = Decimal(str(data["working_hours"]))
        except (InvalidOperation, ValueError, TypeError):
            return jsonify({"error": "working_hours must be numeric"}), 400
        if not working_hours.is_finite() or not Decimal("0") < working_hours <= Decimal("24"):
            return jsonify({"error": "working_hours must be greater than 0 and no more than 24"}), 400
        updates["working_hours"] = working_hours

    if "monthly_compensation" in data:
        try:
            compensation = (
                Decimal(str(data["monthly_compensation"]))
                if data["monthly_compensation"] not in (None, "")
                else None
            )
        except (InvalidOperation, ValueError, TypeError):
            return jsonify({"error": "monthly_compensation must be numeric"}), 400
        if compensation is not None and (
            not compensation.is_finite()
            or compensation < 0
            or compensation > Decimal("9999999999.99")
        ):
            return jsonify({"error": "monthly_compensation must be between 0 and 9999999999.99"}), 400
        updates["monthly_compensation"] = compensation

    department = None
    if "department" in data:
        department_value = data["department"]
        if department_value is not None and not isinstance(department_value, str):
            return jsonify({"error": "department must be text"}), 400
        name = department_value.strip() if isinstance(department_value, str) else ""
        if len(name) > 100:
            return jsonify({"error": "department must be 100 characters or fewer"}), 400
        department = HRDepartment.query.filter(func.lower(HRDepartment.name) == name.lower()).first()
        if name and not department:
            department = HRDepartment(name=name)
        updates["department_id"] = department.id if department else None

    if department and department.id is None:
        db.session.add(department)
        db.session.flush()
        updates["department_id"] = department.id

    if "employment_type" in updates:
        role_name = "intern" if updates["employment_type"] == "intern" else "employee"
        desired_role = Role.query.filter_by(name=role_name).first()
        if not desired_role:
            desired_role = Role(name=role_name, description=f"{role_name.title()} portal access")
            db.session.add(desired_role)
            db.session.flush()
        for role in list(user.roles):
            if role.name in EMPLOYEE_ROLES and role.name != role_name:
                user.roles.remove(role)
        if desired_role not in user.roles:
            user.roles.append(desired_role)

    for field, value in updates.items():
        if field == "active":
            user.active = value
        elif field == "email":
            user.email = value
        elif field == "joining_date":
            profile.joining_date = value
            user.joining_date = datetime.combine(value, time.min, tzinfo=timezone.utc)
        else:
            setattr(profile, field, value)

    _audit(current_user, "employee.updated", "employee", user.id, {"fields": sorted(data.keys())})
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if "official_email" in data and User.query.filter(
            func.lower(User.email) == updates.get("email")
        ).first():
            return jsonify({"error": "An account already uses this email"}), 409
        raise
    return jsonify({"employee": _employee_json(user)}), 200


@hr_bp.get("/api/employee/auth/me")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def employee_me(current_user):
    if not _is_employee(current_user):
        return jsonify({"error": "Employee profile not found"}), 404
    return jsonify({"employee": _employee_json(current_user)}), 200


@hr_bp.get("/api/employee/profile")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def employee_profile(current_user):
    if not _is_employee(current_user):
        return jsonify({"error": "Employee profile not found"}), 404
    return jsonify({"employee": _employee_json(current_user)}), 200


@hr_bp.patch("/api/employee/profile")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def update_employee_profile(current_user):
    profile = EmployeeProfile.query.filter_by(user_id=current_user.id).first()
    if not profile:
        return jsonify({"error": "Employee profile not found"}), 404
    data = request.get_json(silent=True) or {}
    permitted = {"personal_email", "phone", "address", "emergency_contact"}
    if set(data) - permitted:
        return jsonify({"error": "Only personal contact information can be changed here"}), 400
    for field, value in data.items():
        if value is not None and not isinstance(value, str):
            return jsonify({"error": f"{field} must be a string or null"}), 400
        setattr(profile, field, value.strip() if value else None)
    db.session.commit()
    return jsonify({"employee": _employee_json(current_user)}), 200


@hr_bp.get("/api/employee/dashboard")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def employee_dashboard(current_user):
    if not _is_employee(current_user):
        return jsonify({"error": "Employee profile not found"}), 404
    today = datetime.now(IST).date()
    now = datetime.now(IST)
    attendance = EmployeeAttendance.query.filter_by(user_id=current_user.id, attendance_date=today).first()
    month_start = today.replace(day=1)
    present_days = EmployeeAttendance.query.filter(
        EmployeeAttendance.user_id == current_user.id,
        EmployeeAttendance.attendance_date >= month_start,
        EmployeeAttendance.attendance_date <= today,
        EmployeeAttendance.status == "present",
    ).count()
    pending_leaves = EmployeeLeaveRequest.query.filter_by(user_id=current_user.id, status="pending").count()
    open_tickets = EmployeeTicket.query.filter(
        EmployeeTicket.user_id == current_user.id,
        EmployeeTicket.status.in_(("open", "in_progress", "awaiting_employee_response", "reopened")),
    ).count()
    unread_notifications = EmployeeNotification.query.filter_by(user_id=current_user.id, is_read=False).count()
    profile = EmployeeProfile.query.filter_by(user_id=current_user.id).first()
    leave_balances = EmployeeLeaveBalance.query.filter_by(user_id=current_user.id).all()
    upcoming_holidays = CompanyHoliday.query.filter(
        CompanyHoliday.holiday_date >= today,
    ).order_by(CompanyHoliday.holiday_date).limit(5).all()
    absent_days = EmployeeAttendance.query.filter(
        EmployeeAttendance.user_id == current_user.id,
        EmployeeAttendance.attendance_date >= month_start,
        EmployeeAttendance.attendance_date <= today,
        EmployeeAttendance.status == "absent",
    ).count()
    approved_leaves = EmployeeLeaveRequest.query.filter(
        EmployeeLeaveRequest.user_id == current_user.id,
        EmployeeLeaveRequest.status == "approved",
        EmployeeLeaveRequest.start_date <= today,
        EmployeeLeaveRequest.end_date >= month_start,
    ).count()
    return jsonify(
        {
            "employee": _employee_json(current_user),
            "date": today.isoformat(),
            "time": now.strftime("%H:%M"),
            "attendance": _attendance_json(attendance) if attendance else None,
            "working_minutes_today": _working_minutes(attendance),
            "monthly_present_days": present_days,
            "monthly_absent_days": absent_days,
            "approved_leaves": approved_leaves,
            "pending_leave_requests": pending_leaves,
            "open_queries": open_tickets,
            "unread_notifications": unread_notifications,
            "contract_end_date": profile.end_date.isoformat() if profile.end_date else None,
            "leave_balances": [
                {
                    "leave_type": balance.leave_type.name,
                    "available_days": float(balance.entitled_days - balance.used_days),
                }
                for balance in leave_balances
            ],
            "upcoming_holidays": [
                {"date": holiday.holiday_date.isoformat(), "name": holiday.name}
                for holiday in upcoming_holidays
            ],
        }
    ), 200


@hr_bp.post("/api/employee/attendance/check-in")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def attendance_check_in(current_user):
    today = datetime.now(IST).date()
    existing = EmployeeAttendance.query.filter_by(user_id=current_user.id, attendance_date=today).first()
    if existing:
        return jsonify({"error": "Attendance has already been marked today"}), 409
    profile = EmployeeProfile.query.filter_by(user_id=current_user.id).first()
    if not profile:
        return jsonify({"error": "Employee profile not found"}), 404
    record = EmployeeAttendance(
        user_id=current_user.id,
        attendance_date=today,
        check_in_at=datetime.now(timezone.utc),
        work_mode=profile.work_mode,
        employee_remarks=(request.get_json(silent=True) or {}).get("remarks"),
    )
    db.session.add(record)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Attendance has already been marked today"}), 409
    return jsonify({"attendance": _attendance_json(record)}), 201


@hr_bp.post("/api/employee/attendance/check-out")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def attendance_check_out(current_user):
    today = datetime.now(IST).date()
    record = EmployeeAttendance.query.filter_by(user_id=current_user.id, attendance_date=today).with_for_update().first()
    if not record or not record.check_in_at:
        return jsonify({"error": "Check in before checking out"}), 409
    if record.check_out_at:
        return jsonify({"error": "Attendance has already been checked out"}), 409
    now = datetime.now(timezone.utc)
    check_in = record.check_in_at
    if check_in.tzinfo is None:
        check_in = check_in.replace(tzinfo=timezone.utc)
    if now < check_in:
        return jsonify({"error": "Check-out cannot be before check-in"}), 400
    record.check_out_at = now
    record.total_minutes = int((now - check_in).total_seconds() // 60)
    db.session.commit()
    return jsonify({"attendance": _attendance_json(record)}), 200


@hr_bp.get("/api/employee/attendance/history")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def attendance_history(current_user):
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 31, type=int), 1), 100)
    query = EmployeeAttendance.query.filter_by(user_id=current_user.id)
    year = request.args.get("year", type=int)
    month = request.args.get("month", type=int)
    if year and month and 1 <= month <= 12:
        start = date(year, month, 1)
        end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
        query = query.filter(EmployeeAttendance.attendance_date >= start, EmployeeAttendance.attendance_date < end)
    pagination = query.order_by(EmployeeAttendance.attendance_date.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify(
        {
            "items": [_attendance_json(item) for item in pagination.items],
            "page": pagination.page,
            "per_page": pagination.per_page,
            "total": pagination.total,
        }
    ), 200


@hr_bp.get("/api/employee/attendance/export")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def export_own_attendance(current_user):
    query = EmployeeAttendance.query.filter_by(user_id=current_user.id)
    year = request.args.get("year", type=int)
    month = request.args.get("month", type=int)
    if year and month and 1 <= month <= 12:
        start = date(year, month, 1)
        end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
        query = query.filter(EmployeeAttendance.attendance_date >= start, EmployeeAttendance.attendance_date < end)
    rows = query.order_by(EmployeeAttendance.attendance_date.desc()).all()
    response = Response(_attendance_csv(rows), mimetype="text/csv")
    response.headers["Content-Disposition"] = 'attachment; filename="my-attendance.csv"'
    return response


@hr_bp.post("/api/employee/attendance/corrections")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def request_attendance_correction(current_user):
    data = request.get_json(silent=True) or {}
    attendance_id = data.get("attendance_id")
    record = EmployeeAttendance.query.filter_by(id=attendance_id, user_id=current_user.id).first()
    if not record or not data.get("reason") or not data.get("correction_type"):
        return jsonify({"error": "Attendance record, correction type, and reason are required"}), 400
    requested_in = _parse_datetime(data.get("requested_check_in"))
    requested_out = _parse_datetime(data.get("requested_check_out"))
    if data.get("requested_check_in") and not requested_in:
        return jsonify({"error": "requested_check_in must be an ISO timestamp"}), 400
    if data.get("requested_check_out") and not requested_out:
        return jsonify({"error": "requested_check_out must be an ISO timestamp"}), 400
    correction = AttendanceCorrection(
        attendance_id=record.id,
        user_id=current_user.id,
        correction_type=str(data["correction_type"]).strip(),
        requested_check_in_at=requested_in,
        requested_check_out_at=requested_out,
        reason=str(data["reason"]).strip(),
    )
    db.session.add(correction)
    db.session.commit()
    return jsonify({"id": correction.id, "status": correction.status}), 201


@hr_bp.post("/api/admin/hr/attendance-corrections/<int:correction_id>/review")
@token_required
@roles_required(*HR_ROLES)
def review_attendance_correction(current_user, correction_id):
    correction = AttendanceCorrection.query.filter_by(id=correction_id).with_for_update().first_or_404()
    data = request.get_json(silent=True) or {}
    decision = data.get("decision")
    if correction.status != "pending" or decision not in ("approved", "rejected"):
        return jsonify({"error": "Correction is not pending or decision is invalid"}), 409
    before = {
        "check_in": correction.attendance.check_in_at.isoformat() if correction.attendance.check_in_at else None,
        "check_out": correction.attendance.check_out_at.isoformat() if correction.attendance.check_out_at else None,
    }
    if decision == "approved":
        record = correction.attendance
        record.check_in_at = correction.requested_check_in_at or record.check_in_at
        record.check_out_at = correction.requested_check_out_at or record.check_out_at
        if record.check_in_at and record.check_out_at:
            start = record.check_in_at
            end = record.check_out_at
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
            if end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
            if end < start:
                return jsonify({"error": "Requested check-out must be after check-in"}), 400
            record.total_minutes = int((end - start).total_seconds() // 60)
    correction.status = decision
    correction.reviewed_by = current_user.id
    correction.reviewed_at = _utcnow()
    correction.admin_remarks = (data.get("remarks") or "").strip() or None
    _notify(correction.user_id, "Attendance correction update", f"Your correction request was {decision}.", "attendance")
    _audit(
        current_user,
        f"attendance_correction.{decision}",
        "attendance_correction",
        correction.id,
        {
            "before": before,
            "after": {
                "check_in": correction.attendance.check_in_at.isoformat() if correction.attendance.check_in_at else None,
                "check_out": correction.attendance.check_out_at.isoformat() if correction.attendance.check_out_at else None,
            },
        },
    )
    db.session.commit()
    return jsonify({"id": correction.id, "status": correction.status}), 200


@hr_bp.post("/api/employee/leaves")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def apply_for_leave(current_user):
    data = request.get_json(silent=True) or {}
    start = _parse_date(data.get("start_date"))
    end = _parse_date(data.get("end_date"))
    reason = str(data.get("reason") or "").strip()
    leave_type = LeaveType.query.filter_by(id=data.get("leave_type_id"), active=True).first()
    half_day = data.get("half_day", False)
    if not isinstance(half_day, bool):
        return jsonify({"error": "half_day must be a boolean"}), 400
    if not leave_type or not start or not end or end < start or not reason or len(reason) > 5_000:
        return jsonify({"error": "Valid leave type, dates, and reason are required"}), 400
    if start < datetime.now(IST).date():
        return jsonify({"error": "Leave cannot be requested for past dates"}), 400
    if half_day and start != end:
        return jsonify({"error": "Half-day leave must be for one date"}), 400
    overlap = EmployeeLeaveRequest.query.filter(
        EmployeeLeaveRequest.user_id == current_user.id,
        EmployeeLeaveRequest.status.in_(("pending", "under_review", "approved")),
        EmployeeLeaveRequest.start_date <= end,
        EmployeeLeaveRequest.end_date >= start,
    ).first()
    if overlap:
        return jsonify({"error": "Leave dates overlap an existing request"}), 409
    working_days = _business_days(start, end)
    days = Decimal("0.5") if half_day and working_days else Decimal(working_days)
    if days <= 0:
        return jsonify({"error": "The selected dates contain no working days"}), 400
    balance = EmployeeLeaveBalance.query.filter_by(
        user_id=current_user.id,
        leave_type_id=leave_type.id,
    ).first()
    if leave_type.name.lower() != "unpaid leave" and (
        not balance or balance.entitled_days - balance.used_days < days
    ):
        return jsonify({"error": "Leave policy or sufficient leave balance is not configured"}), 409
    leave = EmployeeLeaveRequest(
        user_id=current_user.id,
        leave_type_id=leave_type.id,
        start_date=start,
        end_date=end,
        half_day=half_day,
        requested_days=days,
        reason=reason,
    )
    db.session.add(leave)
    db.session.flush()
    _notify(current_user.id, "Leave request submitted", "Your leave request is awaiting review.", "leave", "/employee/leaves")
    db.session.commit()
    return jsonify({"id": leave.id, "status": leave.status, "requested_days": float(days)}), 201


@hr_bp.get("/api/employee/leaves")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def list_own_leaves(current_user):
    rows = EmployeeLeaveRequest.query.filter_by(user_id=current_user.id).order_by(
        EmployeeLeaveRequest.created_at.desc()
    ).all()
    return jsonify(
        {
            "items": [
                {
                    "id": row.id,
                    "leave_type": row.leave_type.name,
                    "start_date": row.start_date.isoformat(),
                    "end_date": row.end_date.isoformat(),
                    "requested_days": float(row.requested_days),
                    "status": row.status,
                    "reason": row.reason,
                    "admin_remarks": row.admin_remarks,
                }
                for row in rows
            ]
        }
    ), 200


@hr_bp.get("/api/employee/leaves/balance")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def own_leave_balance(current_user):
    rows = EmployeeLeaveBalance.query.filter_by(user_id=current_user.id).all()
    return jsonify(
        {
            "items": [
                {
                    "leave_type": row.leave_type.name,
                    "entitled_days": float(row.entitled_days),
                    "used_days": float(row.used_days),
                    "available_days": float(row.entitled_days - row.used_days),
                }
                for row in rows
            ]
        }
    ), 200


@hr_bp.get("/api/employee/leave-types")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def employee_leave_types(current_user):
    rows = LeaveType.query.filter_by(active=True).order_by(LeaveType.name).all()
    return jsonify({"items": [{"id": row.id, "name": row.name} for row in rows]}), 200


@hr_bp.get("/api/admin/hr/departments")
@token_required
@roles_required(*HR_ROLES)
def list_departments(current_user):
    rows = HRDepartment.query.order_by(HRDepartment.name).all()
    return jsonify({"items": [{"id": row.id, "name": row.name, "active": row.active} for row in rows]}), 200


@hr_bp.post("/api/admin/hr/departments")
@token_required
@roles_required(*HR_ROLES)
def create_department(current_user):
    name = str((request.get_json(silent=True) or {}).get("name") or "").strip()
    if not name or len(name) > 100:
        return jsonify({"error": "Department name is required and must be at most 100 characters"}), 400
    if HRDepartment.query.filter(func.lower(HRDepartment.name) == name.lower()).first():
        return jsonify({"error": "Department already exists"}), 409
    department = HRDepartment(name=name)
    db.session.add(department)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Department already exists"}), 409
    _audit(current_user, "department.created", "department", department.id, {"name": name})
    db.session.commit()
    return jsonify({"id": department.id, "name": department.name}), 201


@hr_bp.get("/api/admin/hr/leave-types")
@token_required
@roles_required(*HR_ROLES)
def admin_leave_types(current_user):
    rows = LeaveType.query.order_by(LeaveType.name).all()
    return jsonify({"items": [{"id": row.id, "name": row.name, "active": row.active} for row in rows]}), 200


@hr_bp.post("/api/admin/hr/leave-types")
@token_required
@roles_required(*HR_ROLES)
def create_leave_type(current_user):
    name = str((request.get_json(silent=True) or {}).get("name") or "").strip()
    if not name or len(name) > 80:
        return jsonify({"error": "Leave type name is required and must be at most 80 characters"}), 400
    if LeaveType.query.filter(func.lower(LeaveType.name) == name.lower()).first():
        return jsonify({"error": "Leave type already exists"}), 409
    leave_type = LeaveType(name=name)
    db.session.add(leave_type)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Leave type already exists"}), 409
    _audit(current_user, "leave_type.created", "leave_type", leave_type.id, {"name": name})
    db.session.commit()
    return jsonify({"id": leave_type.id, "name": leave_type.name}), 201


@hr_bp.put("/api/admin/hr/leave-balances")
@token_required
@roles_required(*HR_ROLES)
def set_leave_balance(current_user):
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id")
    leave_type_id = data.get("leave_type_id")
    balance = EmployeeLeaveBalance.query.filter_by(user_id=user_id, leave_type_id=leave_type_id).first()
    try:
        entitled = Decimal(str(data.get("entitled_days")))
        used = Decimal(
            str(data["used_days"])
            if "used_days" in data
            else balance.used_days if balance else 0
        )
    except (InvalidOperation, ValueError, TypeError):
        return jsonify({"error": "Leave balance values must be numeric"}), 400
    if (
        not entitled.is_finite()
        or not used.is_finite()
        or entitled < 0
        or used < 0
        or used > entitled
    ):
        return jsonify({"error": "Leave balance values are outside the allowed range"}), 400
    if not EmployeeProfile.query.filter_by(user_id=user_id).first() or not LeaveType.query.get(leave_type_id):
        return jsonify({"error": "Employee or leave type not found"}), 404
    if not balance:
        balance = EmployeeLeaveBalance(user_id=user_id, leave_type_id=leave_type_id)
        db.session.add(balance)
    balance.entitled_days = entitled
    balance.used_days = used
    _audit(current_user, "leave_balance.updated", "employee_leave_balance", f"{user_id}:{leave_type_id}")
    db.session.commit()
    return jsonify({"entitled_days": float(entitled), "used_days": float(used)}), 200


@hr_bp.get("/api/admin/hr/attendance")
@token_required
@roles_required(*HR_ROLES)
def admin_attendance_history(current_user):
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 50, type=int), 1), 100)
    query = EmployeeAttendance.query
    attendance_date = _parse_date(request.args.get("date"))
    user_id = request.args.get("user_id", type=int)
    if attendance_date:
        query = query.filter_by(attendance_date=attendance_date)
    if user_id:
        query = query.filter_by(user_id=user_id)
    pagination = query.order_by(EmployeeAttendance.attendance_date.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify(
        {
            "items": [
                {
                    **_attendance_json(row),
                    "employee_id": row.employee.user_id,
                    "employee": _full_name(row.employee),
                }
                for row in pagination.items
            ],
            "page": pagination.page,
            "per_page": pagination.per_page,
            "total": pagination.total,
        }
    ), 200


@hr_bp.get("/api/admin/hr/reports/attendance.csv")
@token_required
@roles_required(*HR_ROLES)
def export_attendance_report(current_user):
    query = EmployeeAttendance.query
    start = _parse_date(request.args.get("start_date"))
    end = _parse_date(request.args.get("end_date"))
    employee_id = request.args.get("user_id", type=int)
    if start:
        query = query.filter(EmployeeAttendance.attendance_date >= start)
    if end:
        query = query.filter(EmployeeAttendance.attendance_date <= end)
    if employee_id:
        query = query.filter(EmployeeAttendance.user_id == employee_id)
    rows = query.order_by(EmployeeAttendance.attendance_date.desc()).limit(10_000).all()
    response = Response(_attendance_csv(rows), mimetype="text/csv")
    response.headers["Content-Disposition"] = 'attachment; filename="hr-attendance-report.csv"'
    _audit(current_user, "report.exported", "attendance_report", None, {"rows": len(rows)})
    db.session.commit()
    return response


@hr_bp.get("/api/admin/hr/attendance-corrections")
@token_required
@roles_required(*HR_ROLES)
def admin_list_attendance_corrections(current_user):
    rows = AttendanceCorrection.query.order_by(AttendanceCorrection.created_at.desc()).limit(200).all()
    return jsonify(
        {
            "items": [
                {
                    "id": row.id,
                    "employee": _full_name(row.employee),
                    "employee_id": row.employee.user_id,
                    "attendance_date": row.attendance.attendance_date.isoformat(),
                    "correction_type": row.correction_type,
                    "requested_check_in": row.requested_check_in_at.isoformat() if row.requested_check_in_at else None,
                    "requested_check_out": row.requested_check_out_at.isoformat() if row.requested_check_out_at else None,
                    "reason": row.reason,
                    "status": row.status,
                }
                for row in rows
            ]
        }
    ), 200


@hr_bp.get("/api/employee/announcements")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def employee_announcements(current_user):
    rows = HRAnnouncement.query.order_by(HRAnnouncement.published_at.desc()).limit(50).all()
    return jsonify(
        {
            "items": [
                {
                    "id": row.id,
                    "title": row.title,
                    "message": row.message,
                    "published_at": row.published_at.isoformat(),
                }
                for row in rows
            ]
        }
    ), 200


@hr_bp.post("/api/admin/hr/announcements")
@token_required
@roles_required(*HR_ROLES)
def publish_announcement(current_user):
    data = request.get_json(silent=True) or {}
    title = str(data.get("title") or "").strip()
    message = str(data.get("message") or "").strip()
    if not title or not message:
        return jsonify({"error": "Title and message are required"}), 400
    announcement = HRAnnouncement(title=title, message=message, created_by=current_user.id)
    db.session.add(announcement)
    db.session.flush()
    employees = db.session.query(EmployeeProfile.user_id).all()
    for (employee_id,) in employees:
        _notify(employee_id, title, message, "announcement", "/employee/notifications")
    _audit(current_user, "announcement.published", "announcement", announcement.id)
    db.session.commit()
    return jsonify({"id": announcement.id}), 201


@hr_bp.get("/api/admin/hr/holidays")
@token_required
@roles_required(*HR_ROLES)
def list_holidays(current_user):
    rows = CompanyHoliday.query.order_by(CompanyHoliday.holiday_date).all()
    return jsonify({"items": [{"id": row.id, "date": row.holiday_date.isoformat(), "name": row.name} for row in rows]}), 200


@hr_bp.post("/api/admin/hr/holidays")
@token_required
@roles_required(*HR_ROLES)
def add_holiday(current_user):
    data = request.get_json(silent=True) or {}
    holiday_date = _parse_date(data.get("date"))
    name = str(data.get("name") or "").strip()
    if not holiday_date or not name:
        return jsonify({"error": "A valid date and holiday name are required"}), 400
    holiday = CompanyHoliday(holiday_date=holiday_date, name=name)
    db.session.add(holiday)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "A holiday is already configured for this date"}), 409
    _audit(current_user, "holiday.created", "holiday", holiday.id, {"date": holiday_date.isoformat()})
    db.session.commit()
    return jsonify({"id": holiday.id, "date": holiday_date.isoformat(), "name": holiday.name}), 201


@hr_bp.get("/api/admin/hr/audit-logs")
@token_required
@roles_required("admin")
def list_hr_audit_logs(current_user):
    page = max(request.args.get("page", 1, type=int), 1)
    pagination = HRAuditLog.query.order_by(HRAuditLog.created_at.desc()).paginate(
        page=page, per_page=50, error_out=False
    )
    return jsonify(
        {
            "items": [
                {
                    "id": row.id,
                    "actor_id": row.actor_id,
                    "actor_role": row.actor_role,
                    "action": row.action,
                    "target_type": row.target_type,
                    "target_id": row.target_id,
                    "changes": row.changes_json,
                    "created_at": row.created_at.isoformat(),
                }
                for row in pagination.items
            ],
            "page": pagination.page,
            "total": pagination.total,
        }
    ), 200


@hr_bp.post("/api/employee/leaves/<int:leave_id>/cancel")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def cancel_own_leave(current_user, leave_id):
    leave = EmployeeLeaveRequest.query.filter_by(id=leave_id, user_id=current_user.id).with_for_update().first()
    if not leave:
        return jsonify({"error": "Leave request not found"}), 404
    if leave.status not in ("pending", "approved") or (leave.status == "approved" and leave.start_date <= datetime.now(IST).date()):
        return jsonify({"error": "This leave request can no longer be cancelled"}), 409
    if leave.status == "approved" and leave.leave_type.name.lower() != "unpaid leave":
        balance = EmployeeLeaveBalance.query.filter_by(
            user_id=current_user.id,
            leave_type_id=leave.leave_type_id,
        ).with_for_update().first()
        if balance:
            balance.used_days = max(Decimal("0"), balance.used_days - leave.requested_days)
    if leave.status == "approved":
        EmployeeAttendance.query.filter(
            EmployeeAttendance.user_id == current_user.id,
            EmployeeAttendance.attendance_date >= leave.start_date,
            EmployeeAttendance.attendance_date <= leave.end_date,
            EmployeeAttendance.status == "on_leave",
            EmployeeAttendance.check_in_at.is_(None),
            EmployeeAttendance.check_out_at.is_(None),
        ).delete(synchronize_session=False)
    leave.status = "cancelled"
    db.session.commit()
    return jsonify({"id": leave.id, "status": leave.status}), 200


@hr_bp.get("/api/admin/hr/leaves")
@token_required
@roles_required(*HR_ROLES)
def admin_list_leaves(current_user):
    status = request.args.get("status", "pending")
    query = EmployeeLeaveRequest.query
    if status != "all":
        query = query.filter_by(status=status)
    rows = query.order_by(EmployeeLeaveRequest.created_at.desc()).limit(200).all()
    return jsonify(
        {
            "items": [
                {
                    "id": row.id,
                    "employee": _full_name(row.employee),
                    "employee_id": row.employee.user_id,
                    "leave_type": row.leave_type.name,
                    "start_date": row.start_date.isoformat(),
                    "end_date": row.end_date.isoformat(),
                    "requested_days": float(row.requested_days),
                    "status": row.status,
                    "reason": row.reason,
                }
                for row in rows
            ]
        }
    ), 200


@hr_bp.post("/api/admin/hr/leaves/<int:leave_id>/review")
@token_required
@roles_required(*HR_ROLES)
def review_leave(current_user, leave_id):
    leave = EmployeeLeaveRequest.query.filter_by(id=leave_id).with_for_update().first_or_404()
    data = request.get_json(silent=True) or {}
    decision = data.get("decision")
    if leave.status != "pending" or decision not in ("approved", "rejected"):
        return jsonify({"error": "Leave request is not pending or decision is invalid"}), 409
    if decision == "approved" and leave.leave_type.name.lower() != "unpaid leave":
        balance = EmployeeLeaveBalance.query.filter_by(
            user_id=leave.user_id,
            leave_type_id=leave.leave_type_id,
        ).with_for_update().first()
        if not balance or balance.entitled_days - balance.used_days < leave.requested_days:
            return jsonify({"error": "Insufficient configured leave balance"}), 409
        balance.used_days += leave.requested_days
    leave.status = decision
    leave.reviewed_by = current_user.id
    leave.reviewed_at = _utcnow()
    leave.admin_remarks = (data.get("remarks") or "").strip() or None
    if decision == "approved":
        day = leave.start_date
        while day <= leave.end_date:
            if day.weekday() < 5 and not CompanyHoliday.query.filter_by(holiday_date=day).first():
                if not EmployeeAttendance.query.filter_by(user_id=leave.user_id, attendance_date=day).first():
                    db.session.add(
                        EmployeeAttendance(
                            user_id=leave.user_id,
                            attendance_date=day,
                            status="on_leave",
                            work_mode="remote",
                        )
                    )
            day += timedelta(days=1)
    _notify(leave.user_id, "Leave request update", f"Your leave request was {decision}.", "leave", "/employee/leaves")
    _audit(current_user, f"leave.{decision}", "leave_request", leave.id)
    db.session.commit()
    return jsonify({"id": leave.id, "status": leave.status}), 200


@hr_bp.post("/api/employee/queries")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def create_employee_ticket(current_user):
    data = request.get_json(silent=True) or {}
    subject = str(data.get("subject") or "").strip()
    message = str(data.get("description") or "").strip()
    category = str(data.get("category") or "").strip()
    priority = str(data.get("priority") or "medium").lower()
    if (
        not subject
        or len(subject) > 200
        or not message
        or len(message) > 10_000
        or not category
        or len(category) > 60
        or priority not in {"low", "medium", "high", "urgent"}
        or not isinstance(data.get("sensitive", False), bool)
    ):
        return jsonify({"error": "Subject, category, description, and a valid priority are required"}), 400
    sensitive = bool(data.get("sensitive", False))
    for _ in range(50):
        year = datetime.now(IST).year
        reference = f"ES-HR-QRY-{year}-{secrets.randbelow(10_000):04d}"
        ticket = EmployeeTicket(
            ticket_ref=reference,
            user_id=current_user.id,
            subject=subject,
            category=category,
            priority=priority,
            sensitive=sensitive,
        )
        db.session.add(ticket)
        try:
            db.session.flush()
            db.session.add(EmployeeTicketMessage(ticket_id=ticket.id, author_id=current_user.id, message=message))
            db.session.commit()
            return jsonify({"id": ticket.id, "ticket_ref": ticket.ticket_ref, "status": ticket.status}), 201
        except IntegrityError:
            db.session.rollback()
    return jsonify({"error": "Could not allocate a ticket reference; please retry"}), 503


@hr_bp.get("/api/employee/queries")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def list_own_tickets(current_user):
    rows = EmployeeTicket.query.filter_by(user_id=current_user.id).order_by(EmployeeTicket.updated_at.desc()).all()
    return jsonify(
        {
            "items": [
                {
                    "id": row.id,
                    "ticket_ref": row.ticket_ref,
                    "subject": row.subject,
                    "category": row.category,
                    "priority": row.priority,
                    "status": row.status,
                    "messages": [
                        {
                            "author": _full_name(message.author),
                            "message": message.message,
                            "created_at": message.created_at.isoformat(),
                        }
                        for message in row.messages
                    ],
                }
                for row in rows
            ]
        }
    ), 200


@hr_bp.post("/api/employee/queries/<int:ticket_id>/reply")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def reply_to_own_ticket(current_user, ticket_id):
    ticket = EmployeeTicket.query.filter_by(id=ticket_id, user_id=current_user.id).first()
    message = str((request.get_json(silent=True) or {}).get("message") or "").strip()
    if not ticket or not message:
        return jsonify({"error": "Ticket not found or message is empty"}), 404 if not ticket else 400
    if ticket.status in ("resolved", "closed"):
        ticket.status = "reopened"
    db.session.add(EmployeeTicketMessage(ticket_id=ticket.id, author_id=current_user.id, message=message))
    db.session.commit()
    return jsonify({"status": ticket.status}), 201


@hr_bp.get("/api/admin/hr/queries")
@token_required
@roles_required(*HR_ROLES)
def admin_list_tickets(current_user):
    query = EmployeeTicket.query
    status = request.args.get("status")
    if status:
        query = query.filter_by(status=status)
    rows = query.order_by(EmployeeTicket.updated_at.desc()).limit(200).all()
    return jsonify(
        {
            "items": [
                {
                    "id": row.id,
                    "ticket_ref": row.ticket_ref,
                    "employee": _full_name(row.employee),
                    "employee_id": row.employee.user_id,
                    "subject": row.subject,
                    "category": row.category,
                    "priority": row.priority,
                    "status": row.status,
                    "sensitive": row.sensitive,
                    "messages": [
                        {"author": _full_name(message.author), "message": message.message}
                        for message in row.messages
                    ],
                }
                for row in rows
            ]
        }
    ), 200


@hr_bp.post("/api/admin/hr/queries/<int:ticket_id>/reply")
@token_required
@roles_required(*HR_ROLES)
def admin_reply_to_ticket(current_user, ticket_id):
    ticket = EmployeeTicket.query.get_or_404(ticket_id)
    if ticket.sensitive and not any(role.name in ("admin", "hr_admin") for role in current_user.roles):
        return jsonify({"error": "You do not have permission to access this ticket"}), 403
    data = request.get_json(silent=True) or {}
    message = str(data.get("message") or "").strip()
    status = data.get("status")
    if not message or (status and status not in {"open", "in_progress", "awaiting_employee_response", "resolved", "closed"}):
        return jsonify({"error": "Message or status is invalid"}), 400
    db.session.add(EmployeeTicketMessage(ticket_id=ticket.id, author_id=current_user.id, message=message))
    if status:
        ticket.status = status
    else:
        ticket.status = "awaiting_employee_response"
    _notify(ticket.user_id, "Employee query update", f"Your ticket {ticket.ticket_ref} received a reply.", "query", "/employee/queries")
    db.session.commit()
    return jsonify({"id": ticket.id, "status": ticket.status}), 201


@hr_bp.get("/api/employee/notifications")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def list_employee_notifications(current_user):
    rows = EmployeeNotification.query.filter_by(user_id=current_user.id).order_by(
        EmployeeNotification.created_at.desc()
    ).limit(100).all()
    return jsonify(
        {
            "items": [
                {
                    "id": row.id,
                    "title": row.title,
                    "message": row.message,
                    "type": row.notification_type,
                    "action_url": row.action_url,
                    "is_read": row.is_read,
                    "created_at": row.created_at.isoformat(),
                }
                for row in rows
            ]
        }
    ), 200


@hr_bp.patch("/api/employee/notifications/<int:notification_id>/read")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def mark_employee_notification_read(current_user, notification_id):
    notification = EmployeeNotification.query.filter_by(id=notification_id, user_id=current_user.id).first()
    if not notification:
        return jsonify({"error": "Notification not found"}), 404
    notification.is_read = True
    db.session.commit()
    return jsonify({"success": True}), 200


@hr_bp.post("/api/employee/notifications/read-all")
@token_required
@roles_required(*EMPLOYEE_ROLES)
def mark_all_employee_notifications_read(current_user):
    EmployeeNotification.query.filter_by(user_id=current_user.id, is_read=False).update(
        {"is_read": True}, synchronize_session=False
    )
    db.session.commit()
    return jsonify({"success": True}), 200


@hr_bp.get("/api/admin/hr/dashboard")
@token_required
@roles_required(*HR_ROLES)
def hr_dashboard(current_user):
    today = datetime.now(IST).date()
    employees = User.query.join(EmployeeProfile, EmployeeProfile.user_id == User.id)
    active_employees = employees.filter(User.active.is_(True))
    active_count = active_employees.count()
    checked_in = EmployeeAttendance.query.filter(
        EmployeeAttendance.attendance_date == today,
        EmployeeAttendance.check_in_at.isnot(None),
    ).with_entities(EmployeeAttendance.user_id).distinct().count()
    active_interns = EmployeeProfile.query.join(
        User,
        User.id == EmployeeProfile.user_id,
    ).filter(
        User.active.is_(True),
        EmployeeProfile.employment_type == "intern",
    ).count()
    upcoming_intern_end_dates = EmployeeProfile.query.join(
        User,
        User.id == EmployeeProfile.user_id,
    ).filter(
        User.active.is_(True),
        EmployeeProfile.employment_type == "intern",
        EmployeeProfile.end_date >= today,
        EmployeeProfile.end_date <= today + timedelta(days=30),
    ).count()
    return jsonify(
        {
            "total_employees": employees.count(),
            "active_employees": active_count,
            "active_interns": active_interns,
            "not_checked_in_today": max(active_count - checked_in, 0),
            "upcoming_intern_end_dates": upcoming_intern_end_dates,
            "present_today": EmployeeAttendance.query.filter_by(attendance_date=today, status="present").count(),
            "on_leave_today": EmployeeAttendance.query.filter_by(attendance_date=today, status="on_leave").count(),
            "pending_leave_requests": EmployeeLeaveRequest.query.filter_by(status="pending").count(),
            "pending_attendance_corrections": AttendanceCorrection.query.filter_by(status="pending").count(),
            "open_queries": EmployeeTicket.query.filter(EmployeeTicket.status.in_(("open", "reopened"))).count(),
        }
    ), 200

