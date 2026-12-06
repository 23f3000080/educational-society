from flask import Blueprint, g, request, jsonify
from flask_login import current_user, login_required
from models import *
from flask_security.utils import hash_password, verify_password
import uuid, random, string
import secrets
import pytz
from datetime import datetime, timedelta, timezone
from communication.email_sender import (
    EmailDeliveryError,
    send_password_reset_confirmation_email,
    send_reset_code_email,
    send_email_verification_otp,
    send_welcome_email,
)
from services.otp import (
    OTPDeliveryError,
    OTPRequestError,
    issue_email_otp,
    otp_expiry_minutes,
    verify_email_otp_code,
)
import jwt
from functools import wraps
from flask import current_app
from sqlalchemy.exc import OperationalError
from sqlalchemy import func

base_bp = Blueprint("base", __name__)
IST = pytz.timezone("Asia/Kolkata")


def _utcnow():
    return datetime.now(pytz.utc).replace(tzinfo=None)


def to_ist_iso(dt_value):
    if not dt_value:
        return None

    if dt_value.tzinfo is None:
        dt_value = pytz.utc.localize(dt_value)

    return dt_value.astimezone(IST).isoformat()

# Unique user_id generator
def generate_unique_user_id():
    while True:
        user_id = 'ST' + ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        
        existing_user_id = User.query.filter_by(user_id=user_id).first()
        
        if not existing_user_id:
            return user_id
        
# JWT generation
def generate_jwt(user, remember_me=False):
    expiry = timedelta(days=7) if remember_me else timedelta(hours=24)

    payload = {
        "user_id": user.id,
        "email": user.email,
        "role": user.roles[0].name if user.roles else "user",
        "fs_uniquifier": user.fs_uniquifier,
        "jti": uuid.uuid4().hex,
        "exp": datetime.now(pytz.utc) + expiry
    }

    # print("Generating JWT with payload:", payload)
    return jwt.encode(
        payload,
        current_app.config["SECRET_KEY"],
        algorithm="HS256"
    )

# Token required decorator
def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization")
        # print("AUTH HEADER RECEIVED:", auth_header)

        if not auth_header:
            return jsonify({"error": "Token missing"}), 401

        # Extract token from "Bearer <token>" format
        if auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
        else:
            token = auth_header  # raw token

        try:
            payload = jwt.decode(
                token,
                current_app.config["SECRET_KEY"],
                algorithms=["HS256"]
            )

            current_user = User.query.get(payload["user_id"])

            if not current_user:
                return jsonify({"error": "User not found"}), 401

            if payload.get("fs_uniquifier") and payload["fs_uniquifier"] != current_user.fs_uniquifier:
                return jsonify({"error": "Token revoked"}), 401
            if payload.get("jti") and RevokedAccessToken.query.filter_by(jti=payload["jti"]).first():
                return jsonify({"error": "Token revoked"}), 401
            if not current_user.active:
                return jsonify({"error": "Account suspended"}), 403

            g.jwt_payload = payload

        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid token"}), 401

        return f(current_user, *args, **kwargs)

    return decorated


def revoke_access_token(current_user, payload):
    token_id = payload.get("jti")
    expires_at = payload.get("exp")
    if not token_id or not expires_at:
        return
    existing = RevokedAccessToken.query.filter_by(jti=token_id).first()
    if not existing:
        db.session.add(
            RevokedAccessToken(
                jti=token_id,
                user_id=current_user.id,
                expires_at=datetime.fromtimestamp(expires_at, timezone.utc),
            )
        )


# Roles required decorator
def roles_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def wrapped(current_user, *args, **kwargs):
            # Extract role names
            user_roles = [role.name for role in current_user.roles]

            if not set(user_roles).intersection(allowed_roles):
                return jsonify({
                    "error": "You do not have permission to access this resource"
                }), 403

            return f(current_user, *args, **kwargs)

        return wrapped
    return decorator

@base_bp.route('/api/auth/register', methods=['POST'])
def register_user():
    data = request.get_json(silent=True)
    # validate fields are empty or null
    if not isinstance(data, dict) or not data:
        return jsonify({"error": "Invalid or missing JSON"}), 400

    for key, value in data.items():
        if not value:
            return jsonify({"error": f"Field '{key}' is required"}), 400

    email = data.get("email")
    if not isinstance(email, str) or not email.strip():
        return jsonify({"error": "A valid email is required"}), 400
    email = email.strip().lower()
    
    # Validate password length
    if len(data.get("password", "")) < 6:
        return jsonify({"error": "Password must be at least 6 characters long"}), 400
    
    # validate password and confirm password
    if data.get("password") != data.get("confirmPassword"):
        return jsonify({"error": "Passwords do not match"}), 400
    
    # validate user exist or not
    existing_user = User.query.filter(func.lower(User.email) == email).first()
    if existing_user:
        return jsonify({"error": "* User already exists *"}), 400

    verified = EmailOTP.query.filter_by(
        email=email,
        purpose="signup",
    ).first()
    now = _utcnow()
    if not verified or not verified.verified_at or verified.expires_at <= now:
        return jsonify({"error": "Please verify your email first"}), 400
    
    # add user in database
    first_name = data.get("fullName").split(" ")[0]
    # last name from 1 to end
    last_name = " ".join(data.get("fullName").split(" ")[1:]) if len(data.get("fullName").split(" ")) > 1 else ""
    hashed_password = hash_password(data.get("password"))

    user_id = generate_unique_user_id()

    # datetime
    itz = pytz.timezone('Asia/Kolkata')
    current_time = datetime.now(itz)

    new_user = User(
        user_id=user_id,
        first_name=first_name,
        last_name=last_name,
        email=email,
        password=hashed_password,
        is_email_verified=True,
        fs_uniquifier=str(uuid.uuid4()),
        is_mobile_verified=False,
        country="N/A",
        joining_date=current_time,
        active=True,
    )
    db.session.add(new_user)
    db.session.commit()
    # create userrole
    user_id = User.query.filter_by(email=email).first().id
    user_role = UsersRoles(user_id=user_id, role_id=2)  # 2 is the role_id for 'user'
    db.session.add(user_role)
    verified.verified_at = None
    db.session.commit()

    try:
        send_welcome_email(new_user.email, new_user.first_name)
    except EmailDeliveryError:
        current_app.logger.warning("Welcome email delivery failed")

    return jsonify({
        "message": "Registration successful! Redirecting to login...",
    }), 200

@base_bp.route("/api/auth/send-email-otp", methods=["POST"])
def send_email_otp_route():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400
    email = data.get("email")

    if not isinstance(email, str) or not email.strip():
        return jsonify({"error": "Email is required"}), 400
    email = email.strip().lower()

    try:
        issue_email_otp(email, "signup", send_email_verification_otp)
    except OTPDeliveryError:
        current_app.logger.warning("Signup OTP email delivery failed")
        return jsonify({"error": "Unable to deliver the OTP email. Please try again later."}), 503
    except OTPRequestError as error:
        return jsonify({"error": str(error)}), error.status_code

    return jsonify({
        "message": f"OTP sent to your email (valid for {otp_expiry_minutes()} minutes)"
    }), 200



@base_bp.route("/api/auth/verify-email-otp", methods=["POST"])
def verify_email_otp():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400
    email = data.get("email")
    otp = data.get("otp")

    if not isinstance(email, str) or not email.strip() or not isinstance(otp, str):
        return jsonify({"error": "Email and OTP required"}), 400
    email = email.strip().lower()

    if not verify_email_otp_code(email, otp, "signup"):
        return jsonify({"error": "Invalid or expired OTP"}), 400

    return jsonify({"message": "Email verified successfully"}), 200


@base_bp.route("/api/auth/send-mobile-otp", methods=["POST"])
@token_required
@roles_required("user", "admin")
def send_mobile_otp_route(current_user):
    data = request.get_json(silent=True) or {}
    mobile_no = (data.get("mobile_no") or current_user.mobile_no or "").strip()

    if not mobile_no:
        return jsonify({"error": "Mobile number is required"}), 400

    otp = str(random.randint(100000, 999999))
    expiry_time = datetime.now() + timedelta(minutes=5)

    MobileOTP.query.filter_by(user_id=current_user.id, mobile_no=mobile_no).delete()
    db.session.add(
        MobileOTP(
            user_id=current_user.id,
            mobile_no=mobile_no,
            otp=otp,
            expires_at=expiry_time
        )
    )
    db.session.commit()

    response = {"message": "OTP stored for mobile verification (valid for 5 minutes)"}
    if current_app.debug:
        response["dev_otp"] = otp

    return jsonify(response), 200


@base_bp.route("/api/auth/verify-mobile-otp", methods=["POST"])
@token_required
@roles_required("user", "admin")
def verify_mobile_otp_route(current_user):
    data = request.get_json(silent=True) or {}
    mobile_no = (data.get("mobile_no") or current_user.mobile_no or "").strip()
    otp = str(data.get("otp", "")).strip()

    if not mobile_no or not otp:
        return jsonify({"error": "mobile_no and otp are required"}), 400

    record = MobileOTP.query.filter_by(
        user_id=current_user.id,
        mobile_no=mobile_no,
        otp=otp
    ).order_by(MobileOTP.id.desc()).first()

    if not record:
        return jsonify({"error": "Invalid OTP"}), 400

    if datetime.now() > record.expires_at:
        MobileOTP.query.filter_by(user_id=current_user.id, mobile_no=mobile_no).delete()
        db.session.commit()
        return jsonify({"error": "OTP expired. Please resend OTP"}), 400

    current_user.mobile_no = mobile_no
    current_user.is_mobile_verified = True

    MobileOTP.query.filter_by(user_id=current_user.id, mobile_no=mobile_no).delete()
    db.session.commit()

    return jsonify({"message": "Mobile number verified successfully"}), 200

# API for login
@base_bp.route('/api/auth/login', methods=['POST'])
def login_user():
    data = request.get_json(silent=True)

    if not isinstance(data, dict) or not data:
        return jsonify({"error": "Invalid or missing JSON"}), 400

    email = data.get("email")
    password = data.get("password")
    remember_me = data.get("rememberMe", False)

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    user = User.query.filter_by(email=email).first()

    if not user:
        return jsonify({"error": "Invalid email"}), 401

    if not verify_password(password, user.password):
        return jsonify({"error": "Invalid password"}), 401

    # check if user active
    if not user.active:
        return jsonify({"error": "You are suspended! Please contact Admin."}), 403

    # ✅ extract role name safely
    role_name = user.roles[0].name if user.roles else "user"

    # ✅ apply mapping rule
    role = "student" if role_name == "user" else role_name

    user_data = {
        "id": user.id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "user_id": user.user_id,
        "role": role,            # ✅ string only
        "email": user.email
    }

    token = generate_jwt(user, remember_me)
    
    now = datetime.now(pytz.utc)
    activity = StudentActivity.query.filter_by(student_id=user.id).first()
    
    if not activity or activity is None:
        # First login
        activity = StudentActivity(
            student_id=user.id,
            last_login=now,
            last_seen_at=now,
            login_count=1,
            ip_address=request.headers.get(
                'X-Forwarded-For',
                request.remote_addr
            ),
            user_agent=request.headers.get('User-Agent')
        )

        db.session.add(activity)
    
    else:
        # Existing student
        activity.last_login = now
        activity.last_seen_at = now
        activity.login_count = (activity.login_count or 0) + 1
        activity.ip_address = request.headers.get(
            'X-Forwarded-For',
            request.remote_addr
        )
        activity.user_agent = request.headers.get('User-Agent')

    db.session.commit()

    return jsonify({
        "success": True,
        "message": "Login successful!",
        "user": user_data,
        "token": token
    }), 200

# heartbeat API
@base_bp.route('/api/heartbeat', methods=['GET'])
@token_required
def heartbeat(current_user):
    activity = StudentActivity.query.filter_by(student_id=current_user.id).first()
    
    if not activity:
        return jsonify({"error": "Activity record not found"}), 404
    
    now = datetime.now(pytz.utc)
    activity.last_seen_at = now
    
    db.session.commit()
    
    return jsonify({
        "message": "Heartbeat received",
        "last_seen_at": to_ist_iso(activity.last_seen_at)
    }), 200

# API for Google Login
@base_bp.route('/api/auth/google-login', methods=['POST'])
def google_login():
    """Handle Google OAuth login - creates session for existing Google users"""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token
    
    data = request.get_json(silent=True)
    
    if not data or not data.get("token"):
        return jsonify({"error": "Google token is required"}), 400
    
    try:
        # Verify Google token
        idinfo = id_token.verify_oauth2_token(
            data.get("token"),
            google_requests.Request()
        )
        
        # Token is valid, get user info
        google_email = idinfo.get("email")
        google_id = idinfo.get("sub")
        first_name = idinfo.get("given_name", "")
        last_name = idinfo.get("family_name", "")
        
        if not google_email:
            return jsonify({"error": "Unable to get email from Google"}), 400
        
        # Find user by email
        user = User.query.filter_by(email=google_email).first()
        
        if not user:
            return jsonify({"error": "User not found. Please sign up first."}), 404
        
        # check if user active
        if not user.active:
            return jsonify({"error": "You are suspended! Please contact Admin."}), 403
        
        # Generate JWT token
        role_name = user.roles[0].name if user.roles else "user"
        role = "student" if role_name == "user" else role_name
        
        user_data = {
            "id": user.id,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "user_id": user.user_id,
            "role": role,
            "email": user.email
        }
        
        token = generate_jwt(user, remember_me=True)
        
        # same as login_user activity update
        now = datetime.now(pytz.utc)
        activity = StudentActivity.query.filter_by(student_id=user.id).first()
        
        if not activity or activity is None:
            # First login
            activity = StudentActivity(
                student_id=user.id,
                last_login=now,
                last_seen_at=now,
                login_count=1,
                ip_address=request.headers.get(
                    'X-Forwarded-For',
                    request.remote_addr
                ),
                user_agent=request.headers.get('User-Agent')
            )

            db.session.add(activity)
        else:
            # Existing student
            activity.last_login = now
            activity.last_seen_at = now
            activity.login_count = (activity.login_count or 0) + 1
            activity.ip_address = request.headers.get(
                'X-Forwarded-For',
                request.remote_addr
            )
            activity.user_agent = request.headers.get('User-Agent')
        
        db.session.commit()
        
        return jsonify({
            "success": True,
            "message": "Google login successful!",
            "user": user_data,
            "token": token
        }), 200
        
    except ValueError as e:
        return jsonify({"error": f"Invalid Google token: {str(e)}"}), 401


# API for Google Sign Up
@base_bp.route('/api/auth/google-signup', methods=['POST'])
def google_signup():
    """Handle Google OAuth signup - creates new account for Google users"""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token
    
    data = request.get_json(silent=True)
    
    if not data or not data.get("token"):
        return jsonify({"error": "Google token is required"}), 400
    
    try:
        # Verify Google token
        idinfo = id_token.verify_oauth2_token(
            data.get("token"),
            google_requests.Request()
        )
        
        # Token is valid, get user info
        google_email = idinfo.get("email")
        google_id = idinfo.get("sub")
        first_name = idinfo.get("given_name", "")
        last_name = idinfo.get("family_name", "")
        
        if not google_email:
            return jsonify({"error": "Unable to get email from Google"}), 400
        
        # Check if user already exists
        existing_user = User.query.filter_by(email=google_email).first()
        
        if existing_user:
            return jsonify({"error": "User with this email already exists. Please login instead."}), 409
        
        # Create new user with random placeholder password.
        # User can set their own password using /api/auth/google-set-password.
        placeholder_password = secrets.token_urlsafe(32)
        user = User(
            email=google_email,
            first_name=first_name,
            last_name=last_name,
            password=hash_password(placeholder_password),
            user_id=generate_unique_user_id(),
            is_email_verified=True,  # Google email is verified by Google
            fs_uniquifier=str(uuid.uuid4()),
            active=True
        )
        
        # Assign default 'student' role
        user_role = Role.query.filter_by(name='user').first()
        if user_role:
            user.roles.append(user_role)
        
        db.session.add(user)
        db.session.commit()

        try:
            send_welcome_email(user.email, user.first_name)
        except EmailDeliveryError:
            current_app.logger.warning("Welcome email delivery failed")
        
        # Generate JWT token
        role = "student"  # New users are students
        
        user_data = {
            "id": user.id,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "user_id": user.user_id,
            "role": role,
            "email": user.email
        }
        
        token = generate_jwt(user, remember_me=True)
        
        return jsonify({
            "success": True,
            "message": "Google signup successful! Account created.",
            "set_password_required": True,
            "user": user_data,
            "token": token
        }), 201
        
    except ValueError as e:
        return jsonify({"error": f"Invalid Google token: {str(e)}"}), 401
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": f"Signup failed: {str(e)}"}), 500
    
# API for logout
@base_bp.route('/api/auth/logout', methods=['POST'])
@token_required
def logout_user(current_user):
    revoke_access_token(current_user, g.get("jwt_payload", {}))
    activity = StudentActivity.query.filter_by(
        student_id=current_user.id
    ).first()

    now = datetime.now(pytz.utc)

    if activity:
        activity.last_seen_at = now
        activity.last_logout = now
        if activity.last_login:
            activity.session_duration = now - activity.last_login
    duration_seconds = (
        int(activity.session_duration.total_seconds())
        if activity and activity.session_duration
        else 0
    )

    db.session.commit()

    return jsonify({
        "success": True,
        "message": "Logout successful",
        "activity": {
            "last_seen_at": activity.last_seen_at.isoformat()
                if activity and activity.last_seen_at else None,

            "last_logout": activity.last_logout.isoformat()
                if activity and activity.last_logout else None,

            "session_duration_seconds": duration_seconds
        }
    }), 200


@base_bp.route('/api/auth/google-set-password', methods=['POST'])
def google_set_password():
    """Allow users authenticated by Google token to set a local password."""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token

    data = request.get_json(silent=True) or {}
    google_token = data.get("token")
    new_password = (data.get("new_password") or "").strip()
    confirm_password = (data.get("confirm_password") or "").strip()

    if not google_token:
        return jsonify({"error": "Google token is required"}), 400

    if not new_password or not confirm_password:
        return jsonify({"error": "new_password and confirm_password are required"}), 400

    if len(new_password) < 6:
        return jsonify({"error": "Password must be at least 6 characters long"}), 400

    if new_password != confirm_password:
        return jsonify({"error": "Passwords do not match"}), 400

    try:
        idinfo = id_token.verify_oauth2_token(
            google_token,
            google_requests.Request()
        )

        google_email = idinfo.get("email")
        if not google_email:
            return jsonify({"error": "Unable to get email from Google"}), 400

        user = User.query.filter_by(email=google_email).first()
        if not user:
            return jsonify({"error": "User not found. Please sign up first."}), 404

        if not user.active:
            return jsonify({"error": "You are suspended! Please contact Admin."}), 403

        user.password = hash_password(new_password)
        db.session.commit()

        return jsonify({"message": "Password set successfully"}), 200

    except ValueError as e:
        return jsonify({"error": f"Invalid Google token: {str(e)}"}), 401
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": f"Failed to set password: {str(e)}"}), 500


# API for forgot password
@base_bp.route('/api/auth/forgot-password', methods=['POST'])
def forgot_password():
    try:
        data = request.get_json(silent=True)

        if not data:
            return jsonify({"error": "Invalid JSON"}), 400

        email = data.get("email")

        if not isinstance(email, str) or not email.strip():
            return jsonify({"error": "Email is required"}), 400
        email = email.strip().lower()

        user = User.query.filter(func.lower(User.email) == email).first()
        if not user:
            return jsonify({"error": "Email not found"}), 404

        try:
            issue_email_otp(user.email, "password_reset", send_reset_code_email)
        except OTPDeliveryError:
            current_app.logger.warning("Password reset email delivery failed")
            return jsonify({"error": "Unable to deliver the reset email. Please try again later."}), 503
        except OTPRequestError as error:
            return jsonify({"error": str(error)}), error.status_code

        return jsonify({
            "message": "Reset code sent to email"
        }), 200
    except OperationalError as e:
        db.session.rollback()
        current_app.logger.exception("Database connection failed during forgot password")
        return jsonify({"error": "Database connection temporarily failed. Please try again."}), 503


@base_bp.route('/api/auth/verify-reset-code', methods=['POST'])
def verify_reset_code():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400

    email = data.get("email")
    code = data.get("code")

    if not isinstance(email, str) or not email.strip() or not code:
        return jsonify({"error": "Email and code required"}), 400
    email = email.strip().lower()

    if not User.query.filter(func.lower(User.email) == email).first():
        return jsonify({"error": "User not found"}), 404

    if not isinstance(code, str) or not verify_email_otp_code(email, code, "password_reset"):
        return jsonify({"error": "Invalid or expired reset code"}), 400

    return jsonify({
        "message": "Code verified. Proceed to reset password"
    }), 200


@base_bp.route('/api/auth/reset-password', methods=['POST'])
def reset_password():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400

    email = data.get("email")
    new_password = data.get("new_password")
    confirm_password = data.get("confirm_password")

    if not all([email, new_password, confirm_password]) or not isinstance(email, str):
        return jsonify({"error": "All fields required"}), 400
    email = email.strip().lower()
    if not email:
        return jsonify({"error": "All fields required"}), 400

    if new_password != confirm_password:
        return jsonify({"error": "Passwords do not match"}), 400

    user = User.query.filter(func.lower(User.email) == email).first()
    if not user:
        return jsonify({"error": "User not found"}), 404

    reset_proof = EmailOTP.query.filter_by(
        email=email,
        purpose="password_reset",
    ).first()
    if (
        not reset_proof
        or not reset_proof.verified_at
        or reset_proof.expires_at <= _utcnow()
    ):
        return jsonify({"error": "Please verify a valid reset code first"}), 400

    user.password = hash_password(new_password)
    reset_proof.verified_at = None
    db.session.commit()

    try:
        send_password_reset_confirmation_email(user.email)
    except EmailDeliveryError:
        current_app.logger.warning("Password reset confirmation email delivery failed")

    return jsonify({
        "message": "Password reset successful"
    }), 200

# contactus API
@base_bp.route('/api/contactus', methods=['POST'])
def contact_us():
    data = request.get_json(silent=True)

    name = data.get("name")
    email = data.get("email")
    issue_type = data.get("issue_type")
    message = data.get("message")

    if not all([name, email, issue_type, message]):
        return jsonify({"error": "All fields required"}), 400

    name = str(name).strip()
    email = str(email).strip().lower()
    message = str(message).strip()

    if not all([name, email, message]):
        return jsonify({"error": "All fields required"}), 400

    new_message = QueryModel(
        person_name=name,
        email=email,
        issue_type=issue_type,
        query_text=message,
        raised_at=datetime.now(timezone.utc)
    )
    db.session.add(new_message)
    db.session.commit()

    return jsonify({
        "message": "Your message has been received. We'll get back to you soon!"
    }), 200

# api to check query status using user email
@base_bp.route('/api/query-status', methods=['POST'])
def query_status():
    data = request.get_json(silent=True)

    email = data.get("email")

    if not email:
        return jsonify({"error": "Email is required"}), 400

    messages = QueryModel.query.filter_by(email=email).all()

    if not messages:
        return jsonify({"error": "No queries found for this email"}), 404

    response_data = []
    for msg in messages:
        response_data.append({
            "id": msg.id,
            "name": msg.person_name,
            "email": msg.email,
            "issue_type": msg.issue_type,
            "query": msg.query_text,
            "raised_at": to_ist_iso(msg.raised_at),
            "response": msg.response_text,
            "status": msg.status,
            "response_at": to_ist_iso(msg.response_at),
            "response_date": to_ist_iso(msg.response_at),
            "responded_by": msg.responded_by

        })

    return jsonify({
        "queries": response_data
    }), 200

# API to get and set subscriber emails
@base_bp.route('/api/subscribers', methods=['GET', 'POST'])
def add_subscribers():
    if request.method == 'POST':
        data = request.get_json(silent=True)
        email = data.get("email")

        if not email:
            return jsonify({"error": "Email is required"}), 400

        existing_subscriber = Subscriber.query.filter_by(email=email).first()
        if existing_subscriber:
            return jsonify({"error": "You are already subscribed"}), 400

        new_subscriber = Subscriber(email=email)
        db.session.add(new_subscriber)
        db.session.commit()

        # response with a cachy message

        return jsonify({"message": "You’re in! Thanks for joining us."}), 200
    else:
        # something went wrong message
        return jsonify({"error": "Invalid request"}), 400