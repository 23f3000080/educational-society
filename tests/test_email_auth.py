import re
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from flask import Flask

from Routes.base_route import base_bp
from communication.email_sender import EmailDeliveryError, send_email_verification_otp
from models import EmailOTP, Role, User, db


class EmailAuthTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            TESTING=True,
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            SECRET_KEY="email-auth-test-key",
            OTP_EXPIRY_MINUTES=5,
            RESEND_API_KEY="re_test_key",
            EMAIL_FROM="noreply@notify.educationalsociety.in",
            EMAIL_FROM_NAME="Educational Society",
        )
        db.init_app(self.app)
        self.app.register_blueprint(base_bp)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    @patch("Routes.base_route.send_email_verification_otp")
    def test_signup_otp_is_hashed_and_never_returned(self, send_email):
        response = self.client.post(
            "/api/auth/send-email-otp",
            json={"email": "student@example.com"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("otp", response.get_json())
        code = send_email.call_args.args[1]
        self.assertRegex(code, re.compile(r"^\d{6}$"))
        record = EmailOTP.query.one()
        self.assertNotEqual(record.otp_hash, code)
        self.assertEqual(record.purpose, "signup")
        self.assertAlmostEqual(
            (record.expires_at - record.created_at).total_seconds(),
            300,
            delta=1,
        )

    @patch("Routes.base_route.send_welcome_email")
    @patch("Routes.base_route.hash_password", return_value="hashed-password")
    @patch("Routes.base_route.send_email_verification_otp")
    def test_successful_verification_invalidates_code_and_permits_registration(
        self, send_email, hash_password, send_welcome
    ):
        db.session.add(Role(id=2, name="user", description="Normal user role"))
        db.session.commit()
        self.client.post("/api/auth/send-email-otp", json={"email": "student@example.com"})
        code = send_email.call_args.args[1]

        verification = self.client.post(
            "/api/auth/verify-email-otp",
            json={"email": "student@example.com", "otp": code},
        )
        self.assertEqual(verification.status_code, 200)
        record = EmailOTP.query.one()
        self.assertIsNone(record.otp_hash)
        self.assertIsNotNone(record.verified_at)

        registration = self.client.post(
            "/api/auth/register",
            json={
                "fullName": "Test Student",
                "email": "student@example.com",
                "password": "secure-password",
                "confirmPassword": "secure-password",
            },
        )
        self.assertEqual(registration.status_code, 200)
        user = User.query.filter_by(email="student@example.com").one()
        self.assertTrue(user.is_email_verified)
        self.assertIsNone(EmailOTP.query.one().verified_at)
        send_welcome.assert_called_once_with("student@example.com", "Test")

    @patch("Routes.base_route.send_email_verification_otp")
    def test_resend_cooldown_and_attempt_limit(self, send_email):
        self.client.post("/api/auth/send-email-otp", json={"email": "student@example.com"})
        cooldown = self.client.post(
            "/api/auth/send-email-otp",
            json={"email": "student@example.com"},
        )
        self.assertEqual(cooldown.status_code, 429)

        record = EmailOTP.query.one()
        for expected_count in range(2, 6):
            record.last_sent_at = datetime.now() - timedelta(seconds=61)
            db.session.commit()
            response = self.client.post(
                "/api/auth/send-email-otp",
                json={"email": "student@example.com"},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(EmailOTP.query.one().generation_count, expected_count)

        record = EmailOTP.query.one()
        record.last_sent_at = datetime.now() - timedelta(seconds=61)
        db.session.commit()
        limited = self.client.post(
            "/api/auth/send-email-otp",
            json={"email": "student@example.com"},
        )
        self.assertEqual(limited.status_code, 429)

    @patch("Routes.base_route.send_email_verification_otp")
    def test_five_invalid_attempts_invalidate_the_code(self, send_email):
        self.client.post("/api/auth/send-email-otp", json={"email": "student@example.com"})
        correct_code = send_email.call_args.args[1]

        for _ in range(5):
            response = self.client.post(
                "/api/auth/verify-email-otp",
                json={"email": "student@example.com", "otp": "000000" if correct_code != "000000" else "000001"},
            )
            self.assertEqual(response.status_code, 400)

        self.assertIsNone(EmailOTP.query.one().otp_hash)
        rejected = self.client.post(
            "/api/auth/verify-email-otp",
            json={"email": "student@example.com", "otp": correct_code},
        )
        self.assertEqual(rejected.status_code, 400)

    @patch("Routes.base_route.hash_password", return_value="new-password-hash")
    @patch("Routes.base_route.send_reset_code_email")
    @patch("Routes.base_route.send_password_reset_confirmation_email")
    def test_password_reset_requires_verified_reset_code_and_consumes_proof(
        self, send_confirmation, send_email, hash_password
    ):
        user = User(
            user_id="ST123456",
            first_name="Test",
            last_name="Student",
            email="student@example.com",
            password="old-password-hash",
            fs_uniquifier="test-user-unique",
            active=True,
        )
        db.session.add(user)
        db.session.commit()

        sent = self.client.post(
            "/api/auth/forgot-password",
            json={"email": "student@example.com"},
        )
        self.assertEqual(sent.status_code, 200)
        code = send_email.call_args.args[1]
        reset_payload = {
            "email": "student@example.com",
            "new_password": "new-password",
            "confirm_password": "new-password",
        }
        premature_reset = self.client.post("/api/auth/reset-password", json=reset_payload)
        self.assertEqual(premature_reset.status_code, 400)

        verified = self.client.post(
            "/api/auth/verify-reset-code",
            json={"email": "student@example.com", "code": code},
        )
        self.assertEqual(verified.status_code, 200)
        reset = self.client.post("/api/auth/reset-password", json=reset_payload)
        self.assertEqual(reset.status_code, 200)
        self.assertEqual(User.query.one().password, "new-password-hash")
        self.assertIsNone(EmailOTP.query.one().verified_at)
        send_confirmation.assert_called_once_with("student@example.com")

    @patch("Routes.base_route.send_email_verification_otp", side_effect=EmailDeliveryError())
    def test_provider_failure_does_not_leave_a_valid_otp(self, send_email):
        response = self.client.post(
            "/api/auth/send-email-otp",
            json={"email": "student@example.com"},
        )
        self.assertEqual(response.status_code, 503)
        self.assertIsNone(EmailOTP.query.one().otp_hash)
        self.assertNotIn("otp", response.get_json())

    @patch("communication.email_sender.resend.Emails.send")
    def test_signup_flow_verifies_code_from_mocked_resend_delivery(self, send):
        response = self.client.post(
            "/api/auth/send-email-otp",
            json={"email": "student@example.com"},
        )
        self.assertEqual(response.status_code, 200)
        payload = send.call_args.args[0]
        code = re.search(r"\b\d{6}\b", payload["text"]).group()
        self.assertNotIn(code, response.get_data(as_text=True))

        verified = self.client.post(
            "/api/auth/verify-email-otp",
            json={"email": "student@example.com", "otp": code},
        )
        self.assertEqual(verified.status_code, 200)


class ResendEmailTests(unittest.TestCase):
    def test_resend_message_has_branded_html_text_and_sender(self):
        app = Flask(__name__)
        app.config.update(
            RESEND_API_KEY="re_test_key",
            EMAIL_FROM="noreply@notify.educationalsociety.in",
            EMAIL_FROM_NAME="Educational Society",
            OTP_EXPIRY_MINUTES=5,
        )
        with app.app_context(), patch("communication.email_sender.resend.Emails.send") as send:
            send_email_verification_otp("student@example.com", "123456")

        payload = send.call_args.args[0]
        self.assertEqual(
            payload["from"],
            "Educational Society <noreply@notify.educationalsociety.in>",
        )
        self.assertEqual(payload["to"], ["student@example.com"])
        self.assertIn("123456", payload["text"])
        self.assertIn("123456", payload["html"])
        self.assertIn("viewport", payload["html"])
        self.assertNotIn("cc", payload)
        self.assertNotIn("bcc", payload)


if __name__ == "__main__":
    unittest.main()
