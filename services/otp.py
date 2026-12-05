import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app

from communication.email_sender import EmailDeliveryError
from models import EmailOTP, db


OTP_LENGTH = 6
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_GENERATION_LIMIT = 5
OTP_GENERATION_WINDOW_MINUTES = 15
OTP_MAX_VERIFICATION_ATTEMPTS = 5


class OTPRequestError(Exception):
    status_code = 400


class OTPRateLimited(OTPRequestError):
    status_code = 429


class OTPDeliveryError(OTPRequestError):
    status_code = 503


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def generate_otp_code():
    return f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"


def keyed_otp_hash(code, purpose, identity):
    secret_key = current_app.config.get("SECRET_KEY")
    if not secret_key:
        raise RuntimeError("SECRET_KEY must be configured to protect OTPs")
    message = f"{purpose}\0{identity}\0{code}".encode("utf-8")
    return hmac.new(str(secret_key).encode("utf-8"), message, hashlib.sha256).hexdigest()


def otp_hash_matches(stored_hash, code, purpose, identity):
    return hmac.compare_digest(
        stored_hash,
        keyed_otp_hash(code, purpose, identity),
    )


def otp_expiry_minutes():
    expiry_minutes = int(current_app.config.get("OTP_EXPIRY_MINUTES", 5))
    if expiry_minutes <= 0:
        raise ValueError("OTP_EXPIRY_MINUTES must be a positive integer")
    return expiry_minutes


def issue_email_otp(email, purpose, deliver):
    email = email.strip().lower()
    now = _utcnow()
    record = (
        EmailOTP.query.filter_by(email=email, purpose=purpose)
        .with_for_update()
        .first()
    )

    if record and record.verified_at and record.expires_at > now:
        raise OTPRequestError("This email has already been verified")
    if record and (now - record.last_sent_at).total_seconds() < OTP_RESEND_COOLDOWN_SECONDS:
        raise OTPRateLimited("Please wait before requesting another code")

    window_start = now - timedelta(minutes=OTP_GENERATION_WINDOW_MINUTES)
    if record and record.generation_window_started_at > window_start:
        if record.generation_count >= OTP_GENERATION_LIMIT:
            raise OTPRateLimited("Too many code requests. Please try again later")
        generation_count = record.generation_count + 1
        generation_window_started_at = record.generation_window_started_at
    else:
        generation_count = 1
        generation_window_started_at = now

    code = generate_otp_code()
    if not record:
        record = EmailOTP(email=email, purpose=purpose)
        db.session.add(record)

    record.otp_hash = keyed_otp_hash(code, purpose, email)
    record.expires_at = now + timedelta(minutes=otp_expiry_minutes())
    record.created_at = now
    record.last_sent_at = now
    record.generation_window_started_at = generation_window_started_at
    record.generation_count = generation_count
    record.attempts = 0
    record.verified_at = None
    db.session.commit()

    try:
        deliver(email, code)
    except EmailDeliveryError:
        record.otp_hash = None
        db.session.commit()
        raise OTPDeliveryError("Unable to deliver the verification email") from None


def verify_email_otp_code(email, code, purpose):
    email = email.strip().lower()
    now = _utcnow()
    record = (
        EmailOTP.query.filter_by(email=email, purpose=purpose)
        .with_for_update()
        .first()
    )
    if not record or not record.otp_hash or record.verified_at:
        return False
    if record.expires_at <= now:
        db.session.delete(record)
        db.session.commit()
        return False

    record.attempts += 1
    if not otp_hash_matches(record.otp_hash, code, purpose, email):
        if record.attempts >= OTP_MAX_VERIFICATION_ATTEMPTS:
            record.otp_hash = None
        db.session.commit()
        return False

    record.otp_hash = None
    record.verified_at = now
    db.session.commit()
    return True
