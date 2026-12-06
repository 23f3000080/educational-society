import os
from dotenv import load_dotenv

load_dotenv()

# from backend.Routes.user_route import CASHFREE_SECRET_KEY
from cashfree_pg.api_client import Cashfree

class Config():
    DEBUG = False
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
        "connect_args": {"sslmode": "require"},
    }

class LocalDevelopmentConfig(Config):
    DEBUG = True

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL")

    SECRET_KEY = os.getenv("SECRET_KEY")
    RESEND_API_KEY = os.getenv("RESEND_API_KEY")
    EMAIL_FROM = os.getenv("EMAIL_FROM", "noreply@notify.educationalsociety.in")
    EMAIL_FROM_NAME = os.getenv("EMAIL_FROM_NAME", "Educational Society")
    OTP_EXPIRY_MINUTES = int(os.getenv("OTP_EXPIRY_MINUTES", "5"))
    EMPLOYEE_PORTAL_URL = os.getenv(
        "EMPLOYEE_PORTAL_URL",
        "https://educationalsociety.in/employee/",
    )

    SECURITY_PASSWORD_HASH = "bcrypt"
    SECURITY_PASSWORD_SALT = os.getenv("SECURITY_PASSWORD_SALT", "this-is-a-password-salt")

    WTF_CSRF_ENABLED = False
    SECURITY_TOKEN_AUTHENTICATION_HEADER = "Authentication-Token"
    SECURITY_TOKEN_AUTHENTICATION_KEY = "auth_token"

    RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
    RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")
    
    # In config.py
    CASHFREE_APP_ID = os.getenv("CASHFREE_APP_ID")
    CASHFREE_SECRET_KEY = os.getenv("CASHFREE_SECRET_KEY")
    CASHFREE_ENVIRONMENT = os.getenv("CASHFREE_ENVIRONMENT", "production").lower()
    CASHFREE_API_URL = os.getenv(
        "CASHFREE_API_URL",
        "https://sandbox.cashfree.com/pg" if CASHFREE_ENVIRONMENT == "sandbox" else "https://api.cashfree.com/pg",
    )

    # Initialize Cashfree
    from cashfree_pg.api_client import Cashfree
    Cashfree.XClientId = CASHFREE_APP_ID
    Cashfree.XClientSecret = CASHFREE_SECRET_KEY
    Cashfree.XEnvironment = Cashfree.SANDBOX if CASHFREE_ENVIRONMENT == "sandbox" else Cashfree.PRODUCTION
