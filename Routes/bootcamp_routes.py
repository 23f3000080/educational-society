from flask import Blueprint, request, jsonify, Response
from datetime import datetime, timezone
from email_validator import validate_email, EmailNotValidError
from sqlalchemy import or_, func
from sqlalchemy.exc import IntegrityError
import csv
import io
import html
import re
import time

from models import db, Bootcamp, BootcampRegistration
from Routes.base_route import token_required, roles_required
from communication.email_sender import send_bootcamp_confirmation_email
from services.bootcamp_registration import registration_closure_reason


bootcamp_bp = Blueprint("bootcamp", __name__)

_rate_buckets = {}


def _cleanup_rate_bucket(key):
    now = time.monotonic()
    timestamps = [value for value in _rate_buckets.get(key, []) if now - value < 60]
    _rate_buckets[key] = timestamps
    return timestamps


def _rate_limit(request, limit=10):
    key = f"{request.remote_addr}:{request.path}"
    timestamps = _cleanup_rate_bucket(key)
    if len(timestamps) >= limit:
        return True
    timestamps.append(time.monotonic())
    return False


def _clean(value, max_length=None):
    if value is None:
        return None
    result = html.escape(str(value).strip())
    if max_length:
        result = result[:max_length]
    return result or None


def _phone(value):
    value = re.sub(r"[^\d+]", "", str(value or "").strip())
    if value.startswith("+"):
        digits = value[1:]
    else:
        digits = value
        if len(digits) == 10:
            digits = "91" + digits
        elif len(digits) > 10:
            digits = digits.lstrip("0")
    if not (10 <= len(digits) <= 15):
        raise ValueError("Enter a valid WhatsApp number")
    return "+" + digits


def _parse_date(value, field_name):
    if not value:
        return None
    try:
        if isinstance(value, str):
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        return value
    except (TypeError, ValueError):
        raise ValueError(f"Invalid {field_name}")


def _bootcamp_json(bootcamp):
    return {
        "id": bootcamp.id,
        "title": bootcamp.title,
        "slug": bootcamp.slug,
        "description": bootcamp.description,
        "curriculum": bootcamp.curriculum or [],
        "start_date": bootcamp.start_date.isoformat() if bootcamp.start_date else None,
        "end_date": bootcamp.end_date.isoformat() if bootcamp.end_date else None,
        "registration_start_date": bootcamp.registration_start_date.isoformat() if bootcamp.registration_start_date else None,
        "registration_end_date": bootcamp.registration_end_date.isoformat() if bootcamp.registration_end_date else None,
        "meeting_link": bootcamp.meeting_link,
        "whatsapp_group_link": bootcamp.whatsapp_group_link,
        "max_participants": bootcamp.max_participants,
        "certificate_enabled": bootcamp.certificate_enabled,
        "registration_open": bootcamp.registration_open,
        "is_active": bootcamp.is_active,
    }


def _registration_json(registration):
    return {
        "id": registration.id,
        "registration_number": registration.registration_number,
        "full_name": registration.full_name,
        "email": registration.email,
        "phone": registration.phone,
        "age_group": registration.age_group,
        "city": registration.city,
        "state": registration.state,
        "education_level": registration.education_level,
        "institution_name": registration.institution_name,
        "course": registration.course,
        "year_of_study": registration.year_of_study,
        "coding_experience": registration.coding_experience,
        "interested_area": registration.interested_area,
        "motivation": registration.motivation,
        "referral_source": registration.referral_source,
        "referral_code": registration.referral_code,
        "marketing_consent": registration.marketing_consent,
        "utm_source": registration.utm_source,
        "utm_medium": registration.utm_medium,
        "utm_campaign": registration.utm_campaign,
        "utm_content": registration.utm_content,
        "registration_status": registration.registration_status,
        "attendance_status": registration.attendance_status,
        "email_sent": registration.email_sent,
        "created_at": registration.created_at.isoformat() if registration.created_at else None,
    }


def _generate_registration_number(bootcamp_id):
    year = datetime.now(timezone.utc).year
    highest = (
        db.session.query(BootcampRegistration.registration_number)
        .filter(BootcampRegistration.bootcamp_id == bootcamp_id)
        .order_by(BootcampRegistration.id.desc())
        .first()
    )
    sequence = (highest and int(highest[0][-5:]) + 1) or 1
    while True:
        candidate = f"ES-BC-{year}-{sequence:05d}"
        if not BootcampRegistration.query.filter_by(registration_number=candidate).first():
            return candidate
        sequence += 1


@bootcamp_bp.route("/api/bootcamps/active", methods=["GET"])
def active_bootcamps():
    bootcamps = Bootcamp.query.filter_by(is_active=True).order_by(Bootcamp.created_at.desc()).all()
    return jsonify({"bootcamps": [_bootcamp_json(item) for item in bootcamps]}), 200


@bootcamp_bp.route("/api/bootcamps/<slug>", methods=["GET"])
def get_bootcamp(slug):
    bootcamp = Bootcamp.query.filter_by(slug=slug, is_active=True).first()
    if not bootcamp:
        return jsonify({"error": "Bootcamp not found"}), 404
    return jsonify({"bootcamp": _bootcamp_json(bootcamp)}), 200


@bootcamp_bp.route("/api/bootcamps/<slug>/register", methods=["POST"])
def register_bootcamp(slug):
    if _rate_limit(request, 10):
        return jsonify({"error": "Too many attempts. Please try again later."}), 429

    data = request.get_json(silent=True) or {}
    errors = {}

    full_name = _clean(data.get("full_name"), 150)
    email = (_clean(data.get("email"), 255) or "").lower()
    age_group = _clean(data.get("age_group"), 50)
    education_level = _clean(data.get("education_level"), 100)
    terms_accepted = data.get("terms_accepted") is True

    if not full_name:
        errors["full_name"] = "Full name is required"
    if not email:
        errors["email"] = "Email address is required"
    else:
        try:
            email = validate_email(email, check_deliverability=False).normalized.lower()
        except EmailNotValidError:
            errors["email"] = "Enter a valid email address"
    try:
        phone = _phone(data.get("phone"))
    except ValueError as exc:
        phone = None
        errors["phone"] = str(exc)
    if not age_group:
        errors["age_group"] = "Age group is required"
    if not education_level:
        errors["education_level"] = "Current education level is required"
    if not terms_accepted:
        errors["terms_accepted"] = "You must accept the Privacy Policy and Terms"
    if errors:
        return jsonify({"error": "Please correct the highlighted fields", "field_errors": errors}), 400

    bootcamp = Bootcamp.query.filter_by(slug=slug, is_active=True).first()
    if not bootcamp:
        return jsonify({"error": "This bootcamp is not available"}), 404

    error_messages = {
        "closed": "Registrations are currently closed",
        "not_yet_open": "Registration is not open yet",
        "deadline_passed": "Registration deadline has passed",
        "capacity_reached": "This bootcamp has reached its registration capacity",
    }
    closure_reason = registration_closure_reason(bootcamp, check_capacity=False)
    if closure_reason:
        return jsonify({"error": error_messages[closure_reason]}), 409

    duplicate = BootcampRegistration.query.filter(
        BootcampRegistration.bootcamp_id == bootcamp.id,
        or_(func.lower(BootcampRegistration.email) == email, BootcampRegistration.phone == phone),
    ).first()
    if duplicate:
        return jsonify({"error": "You are already registered for this bootcamp"}), 409

    closure_reason = registration_closure_reason(bootcamp)
    if closure_reason:
        return jsonify({"error": error_messages[closure_reason]}), 409

    registration = BootcampRegistration(
        bootcamp_id=bootcamp.id,
        registration_number=_generate_registration_number(bootcamp.id),
        full_name=full_name,
        email=email,
        phone=phone,
        age_group=age_group,
        city=_clean(data.get("city"), 100),
        state=_clean(data.get("state"), 100),
        education_level=education_level,
        institution_name=_clean(data.get("institution_name"), 200),
        course=_clean(data.get("course"), 150),
        year_of_study=_clean(data.get("year_of_study"), 50),
        coding_experience=_clean(data.get("coding_experience"), 50),
        interested_area=_clean(data.get("interested_area"), 100),
        motivation=_clean(data.get("motivation"), 2000),
        referral_source=_clean(data.get("referral_source"), 100),
        referral_code=_clean(data.get("referral_code"), 100),
        terms_accepted=True,
        marketing_consent=data.get("marketing_consent") is True,
        utm_source=_clean(data.get("utm_source"), 100),
        utm_medium=_clean(data.get("utm_medium"), 100),
        utm_campaign=_clean(data.get("utm_campaign"), 100),
        utm_content=_clean(data.get("utm_content"), 100),
        registration_status="confirmed",
        attendance_status="not_attended",
    )
    db.session.add(registration)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "You are already registered for this bootcamp"}), 409

    try:
        send_bootcamp_confirmation_email(
            registration.email,
            registration.full_name,
            bootcamp.title,
            registration.registration_number,
            bootcamp.start_date,
            bootcamp.whatsapp_group_link,
        )
        registration.email_sent = True
        db.session.commit()
    except Exception:
        db.session.rollback()

    db.session.refresh(registration)
    return jsonify({
        "message": "Registration successful",
        "registration": {
            "registration_number": registration.registration_number,
            "full_name": registration.full_name,
            "bootcamp_name": bootcamp.title,
            "start_date": bootcamp.start_date.isoformat() if bootcamp.start_date else None,
            "duration": "7 Days",
            "email_sent": registration.email_sent,
            "whatsapp_group_link": bootcamp.whatsapp_group_link,
        },
    }), 201


@bootcamp_bp.route("/api/admin/bootcamps", methods=["GET"])
@token_required
@roles_required("admin")
def admin_list_bootcamps(current_user):
    bootcamps = Bootcamp.query.order_by(Bootcamp.created_at.desc()).all()
    return jsonify({"bootcamps": [_bootcamp_json(item) for item in bootcamps]}), 200


@bootcamp_bp.route("/api/admin/bootcamps", methods=["POST"])
@token_required
@roles_required("admin")
def admin_create_bootcamp(current_user):
    data = request.get_json(silent=True) or {}
    slug = re.sub(r"[^a-z0-9]+", "-", str(data.get("slug") or data.get("title") or "").lower()).strip("-")
    if not slug or not _clean(data.get("title"), 200):
        return jsonify({"error": "Title and slug are required"}), 400
    if Bootcamp.query.filter_by(slug=slug).first():
        return jsonify({"error": "A bootcamp with this slug already exists"}), 409
    try:
        bootcamp = Bootcamp(
            title=_clean(data.get("title"), 200),
            slug=slug,
            description=_clean(data.get("description")),
            curriculum=data.get("curriculum") if isinstance(data.get("curriculum"), list) else [],
            start_date=datetime.strptime(data["start_date"], "%Y-%m-%d").date() if data.get("start_date") else None,
            end_date=datetime.strptime(data["end_date"], "%Y-%m-%d").date() if data.get("end_date") else None,
            registration_start_date=_parse_date(data.get("registration_start_date"), "registration start date"),
            registration_end_date=_parse_date(data.get("registration_end_date"), "registration end date"),
            meeting_link=_clean(data.get("meeting_link"), 500),
            whatsapp_group_link=_clean(data.get("whatsapp_group_link"), 500),
            max_participants=data.get("max_participants"),
            certificate_enabled=data.get("certificate_enabled") is not False,
            registration_open=data.get("registration_open") is not False,
            is_active=data.get("is_active") is not False,
        )
    except (ValueError, KeyError) as exc:
        return jsonify({"error": str(exc)}), 400
    db.session.add(bootcamp)
    db.session.commit()
    return jsonify({"bootcamp": _bootcamp_json(bootcamp)}), 201


@bootcamp_bp.route("/api/admin/bootcamps/<int:bootcamp_id>", methods=["PUT"])
@token_required
@roles_required("admin")
def admin_update_bootcamp(current_user, bootcamp_id):
    bootcamp = db.session.get(Bootcamp, bootcamp_id)
    if not bootcamp:
        return jsonify({"error": "Bootcamp not found"}), 404
    data = request.get_json(silent=True) or {}
    if data.get("title"):
        bootcamp.title = _clean(data["title"], 200)
    if data.get("slug"):
        bootcamp.slug = re.sub(r"[^a-z0-9]+", "-", str(data["slug"]).lower()).strip("-")
    if "description" in data:
        bootcamp.description = _clean(data["description"])
    if "curriculum" in data and isinstance(data["curriculum"], list):
        bootcamp.curriculum = data["curriculum"]
    if "start_date" in data:
        bootcamp.start_date = datetime.strptime(data["start_date"], "%Y-%m-%d").date() if data["start_date"] else None
    if "end_date" in data:
        bootcamp.end_date = datetime.strptime(data["end_date"], "%Y-%m-%d").date() if data["end_date"] else None
    if "registration_start_date" in data:
        bootcamp.registration_start_date = _parse_date(data["registration_start_date"], "registration start date")
    if "registration_end_date" in data:
        bootcamp.registration_end_date = _parse_date(data["registration_end_date"], "registration end date")
    for field in ("meeting_link", "whatsapp_group_link"):
        if field in data:
            setattr(bootcamp, field, _clean(data[field], 500))
    if "max_participants" in data:
        bootcamp.max_participants = data["max_participants"]
    if "certificate_enabled" in data:
        bootcamp.certificate_enabled = bool(data["certificate_enabled"])
    if "registration_open" in data:
        bootcamp.registration_open = bool(data["registration_open"])
    if "is_active" in data:
        bootcamp.is_active = bool(data["is_active"])
    db.session.commit()
    return jsonify({"bootcamp": _bootcamp_json(bootcamp)}), 200


@bootcamp_bp.route("/api/admin/bootcamps/<int:bootcamp_id>/registrations", methods=["GET"])
@token_required
@roles_required("admin")
def admin_registrations(current_user, bootcamp_id):
    bootcamp = db.session.get(Bootcamp, bootcamp_id)
    if not bootcamp:
        return jsonify({"error": "Bootcamp not found"}), 404
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 20, type=int), 1), 100)
    search = request.args.get("search", "").strip()
    education = request.args.get("education", "").strip()
    source = request.args.get("source", "").strip()
    status = request.args.get("status", "").strip()
    attendance = request.args.get("attendance", "").strip()
    query = BootcampRegistration.query.filter_by(bootcamp_id=bootcamp_id)
    if search:
        pattern = f"%{search}%"
        query = query.filter(or_(
            BootcampRegistration.full_name.ilike(pattern),
            BootcampRegistration.email.ilike(pattern),
            BootcampRegistration.phone.ilike(pattern),
            BootcampRegistration.registration_number.ilike(pattern),
        ))
    if education:
        query = query.filter(BootcampRegistration.education_level == education)
    if source:
        query = query.filter(BootcampRegistration.referral_source == source)
    if status:
        query = query.filter(BootcampRegistration.registration_status == status)
    if attendance:
        query = query.filter(BootcampRegistration.attendance_status == attendance)
    paginated = query.order_by(BootcampRegistration.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        "registrations": [_registration_json(item) for item in paginated.items],
        "pagination": {"page": paginated.page, "pages": paginated.pages, "total": paginated.total, "per_page": paginated.per_page},
    }), 200


@bootcamp_bp.route("/api/admin/bootcamps/<int:bootcamp_id>/analytics", methods=["GET"])
@token_required
@roles_required("admin")
def admin_bootcamp_analytics(current_user, bootcamp_id):
    bootcamp = db.session.get(Bootcamp, bootcamp_id)
    if not bootcamp:
        return jsonify({"error": "Bootcamp not found"}), 404
    registrations = BootcampRegistration.query.filter_by(bootcamp_id=bootcamp_id).all()
    today = datetime.now(timezone.utc).date()

    def distribution(field):
        values = {}
        for item in registrations:
            key = getattr(item, field) or "Other"
            values[key] = values.get(key, 0) + 1
        return [{"name": key, "count": count} for key, count in sorted(values.items(), key=lambda pair: (-pair[1], pair[0]))]

    daily = {}
    for item in registrations:
        key = item.created_at.date().isoformat() if item.created_at else today.isoformat()
        daily[key] = daily.get(key, 0) + 1

    return jsonify({
        "kpis": {
            "total_registrations": len(registrations),
            "today_registrations": sum(1 for item in registrations if item.created_at and item.created_at.date() == today),
            "confirmed_students": sum(item.registration_status == "confirmed" for item in registrations),
            "attended_students": sum(item.attendance_status in ("present", "attended") for item in registrations),
            "completed_students": sum(item.registration_status == "completed" for item in registrations),
            "registration_capacity": bootcamp.max_participants,
            "marketing_opt_ins": sum(bool(item.marketing_consent) for item in registrations),
        },
        "daily_registrations": [{"date": key, "count": count} for key, count in sorted(daily.items())],
        "sources": distribution("referral_source"),
        "education_levels": distribution("education_level"),
        "coding_experience": distribution("coding_experience"),
        "interests": distribution("interested_area"),
        "states": distribution("state"),
    }), 200


@bootcamp_bp.route("/api/admin/bootcamp-registrations/<int:registration_id>/status", methods=["PATCH"])
@token_required
@roles_required("admin")
def admin_update_registration_status(current_user, registration_id):
    registration = db.session.get(BootcampRegistration, registration_id)
    if not registration:
        return jsonify({"error": "Registration not found"}), 404
    data = request.get_json(silent=True) or {}
    if data.get("registration_status"):
        registration.registration_status = _clean(data["registration_status"], 30)
    if data.get("attendance_status"):
        registration.attendance_status = _clean(data["attendance_status"], 30)
    db.session.commit()
    return jsonify({"registration": _registration_json(registration)}), 200


@bootcamp_bp.route("/api/admin/bootcamps/<int:bootcamp_id>/registrations/export", methods=["GET"])
@token_required
@roles_required("admin")
def admin_export_registrations(current_user, bootcamp_id):
    bootcamp = db.session.get(Bootcamp, bootcamp_id)
    if not bootcamp:
        return jsonify({"error": "Bootcamp not found"}), 404
    registrations = BootcampRegistration.query.filter_by(bootcamp_id=bootcamp_id).order_by(BootcampRegistration.created_at.desc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Registration ID", "Student Name", "Email", "WhatsApp Number", "Education Level", "Interested Course", "Referral Source", "Registration Date", "Registration Status", "Attendance Status"])
    for item in registrations:
        writer.writerow([item.registration_number, item.full_name, item.email, item.phone, item.education_level, item.interested_area, item.referral_source, item.created_at.isoformat() if item.created_at else "", item.registration_status, item.attendance_status])
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename=bootcamp-{bootcamp.slug}-registrations.csv"})


@bootcamp_bp.route("/api/admin/bootcamp-registrations/<int:registration_id>/resend-email", methods=["POST"])
@token_required
@roles_required("admin")
def admin_resend_bootcamp_email(current_user, registration_id):
    registration = db.session.get(BootcampRegistration, registration_id)
    if not registration:
        return jsonify({"error": "Registration not found"}), 404
    bootcamp = registration.bootcamp
    try:
        send_bootcamp_confirmation_email(
            registration.email,
            registration.full_name,
            bootcamp.title,
            registration.registration_number,
            bootcamp.start_date,
            bootcamp.whatsapp_group_link,
        )
        registration.email_sent = True
        db.session.commit()
        return jsonify({"message": "Confirmation email sent"}), 200
    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to send the confirmation email"}), 502
