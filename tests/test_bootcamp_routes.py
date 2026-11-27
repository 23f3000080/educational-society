import unittest
from unittest.mock import patch
from datetime import date, datetime, timezone, timedelta

from flask import Flask

from models import db, Bootcamp, BootcampRegistration
from Routes.bootcamp_routes import bootcamp_bp


class BootcampRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            TESTING=True,
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            SECRET_KEY="test-secret",
        )
        db.init_app(self.app)
        self.app.register_blueprint(bootcamp_bp)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.bootcamp = Bootcamp(
            title="Free 7 Days Coding Bootcamp",
            slug="free-7-days-coding-bootcamp",
            description="Beginner coding bootcamp",
            curriculum=[{"day": 1, "title": "HTML"}],
            start_date=date(2026, 12, 9),
            end_date=date(2026, 12, 15),
            registration_end_date=datetime.now(timezone.utc) + timedelta(days=30),
            max_participants=100,
            certificate_enabled=True,
            registration_open=True,
            is_active=True,
        )
        db.session.add(self.bootcamp)
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def payload(self, email="student@example.com", phone="+919876543210"):
        return {
            "full_name": "Test Student",
            "email": email,
            "phone": phone,
            "age_group": "18-24",
            "city": "Patna",
            "state": "Bihar",
            "education_level": "Undergraduate Student",
            "institution_name": "Test University",
            "coding_experience": "Complete Beginner",
            "interested_area": "Python Programming",
            "terms_accepted": True,
            "marketing_consent": True,
            "utm_source": "instagram",
            "utm_medium": "social",
            "utm_campaign": "bootcamp-launch",
        }

    @patch("Routes.bootcamp_routes.send_bootcamp_confirmation_email")
    def test_successful_registration_and_utms(self, send_email):
        response = self.client.post(
            "/api/bootcamps/free-7-days-coding-bootcamp/register",
            json=self.payload(),
        )
        self.assertEqual(response.status_code, 201)
        registration = BootcampRegistration.query.one()
        self.assertTrue(registration.registration_number.startswith("ES-BC-"))
        self.assertEqual(registration.utm_source, "instagram")
        self.assertTrue(send_email.called)

    def test_invalid_form_submission(self):
        response = self.client.post(
            "/api/bootcamps/free-7-days-coding-bootcamp/register",
            json={"email": "bad"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("field_errors", response.get_json())

    @patch("Routes.bootcamp_routes.send_bootcamp_confirmation_email")
    def test_duplicate_email_registration(self, send_email):
        self.payload()
        first = self.client.post("/api/bootcamps/free-7-days-coding-bootcamp/register", json=self.payload())
        second = self.client.post("/api/bootcamps/free-7-days-coding-bootcamp/register", json=self.payload(email="STUDENT@example.com"))
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)

    @patch("Routes.bootcamp_routes.send_bootcamp_confirmation_email")
    def test_duplicate_phone_registration(self, send_email):
        first = self.client.post("/api/bootcamps/free-7-days-coding-bootcamp/register", json=self.payload())
        second = self.client.post(
            "/api/bootcamps/free-7-days-coding-bootcamp/register",
            json=self.payload(email="other@example.com", phone="9876543210"),
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)

    def test_closed_bootcamp_registration(self):
        self.bootcamp.registration_end_date = datetime.now(timezone.utc) - timedelta(days=1)
        db.session.commit()
        response = self.client.post(
            "/api/bootcamps/free-7-days-coding-bootcamp/register",
            json=self.payload(),
        )
        self.assertEqual(response.status_code, 409)

    def test_manually_closed_registration(self):
        self.bootcamp.registration_open = False
        db.session.commit()
        response = self.client.post(
            "/api/bootcamps/free-7-days-coding-bootcamp/register",
            json=self.payload(),
        )
        self.assertEqual(response.status_code, 409)

    def test_registration_capacity_limit(self):
        self.bootcamp.max_participants = 1
        db.session.add(BootcampRegistration(
            bootcamp_id=self.bootcamp.id,
            registration_number="ES-BC-2026-00001",
            full_name="Existing Student",
            email="existing@example.com",
            phone="+919111111111",
            age_group="18-24",
            education_level="Graduate",
            terms_accepted=True,
        ))
        db.session.commit()
        response = self.client.post(
            "/api/bootcamps/free-7-days-coding-bootcamp/register",
            json=self.payload(),
        )
        self.assertEqual(response.status_code, 409)

    @patch("Routes.bootcamp_routes.send_bootcamp_confirmation_email", side_effect=Exception("SMTP unavailable"))
    def test_confirmation_email_failure_is_preserved_as_success(self, send_email):
        response = self.client.post(
            "/api/bootcamps/free-7-days-coding-bootcamp/register",
            json=self.payload(),
        )
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.get_json()["registration"]["email_sent"])

    def test_unauthorized_admin_access(self):
        response = self.client.get("/api/admin/bootcamps")
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
