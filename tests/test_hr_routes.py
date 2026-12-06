import re
import unittest
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from flask import Flask
from flask_security import Security, SQLAlchemyUserDatastore
from flask_security.utils import hash_password

from Routes.base_route import generate_jwt
from Routes.hr_routes import generate_employee_id, hr_bp
from models import (
    CompanyHoliday,
    EmployeeActivationToken,
    EmployeeAttendance,
    EmployeeLeaveBalance,
    EmployeeLeaveRequest,
    EmployeeProfile,
    HRAnnouncement,
    HRDepartment,
    LeaveType,
    Role,
    User,
    db,
)


class HRRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            TESTING=True,
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            SECRET_KEY="hr-route-test-secret",
            SECURITY_PASSWORD_HASH="bcrypt",
            SECURITY_PASSWORD_SALT="hr-route-test-salt",
            SECURITY_PASSWORD_SINGLE_HASH=None,
        )
        db.init_app(self.app)
        Security(self.app, SQLAlchemyUserDatastore(db, User, Role))
        self.app.register_blueprint(hr_bp)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.admin_role = Role(name="admin", description="Admin")
        self.employee_role = Role(name="employee", description="Employee")
        self.intern_role = Role(name="intern", description="Intern")
        self.student_role = Role(name="user", description="Student")
        db.session.add_all([self.admin_role, self.employee_role, self.intern_role, self.student_role])
        self.admin = self.make_user("ADM00001", "admin@example.com", "admin")
        db.session.commit()
        self.admin_token = generate_jwt(self.admin)
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def make_user(self, user_id, email, role_name, *, active=True, password="correct-horse-battery"):
        user = User(
            user_id=user_id,
            first_name=email.split("@")[0],
            last_name="Test",
            email=email,
            password=hash_password(password),
            fs_uniquifier=f"{user_id}-unique",
            active=active,
        )
        user.roles.append({
            "admin": self.admin_role,
            "employee": self.employee_role,
            "intern": self.intern_role,
            "student": self.student_role,
        }[role_name])
        db.session.add(user)
        db.session.flush()
        if role_name in ("employee", "intern"):
            department = HRDepartment.query.filter_by(name="Engineering").first()
            if not department:
                department = HRDepartment(name="Engineering")
                db.session.add(department)
                db.session.flush()
            db.session.add(
                EmployeeProfile(
                    user_id=user.id,
                    department_id=department.id,
                    employment_type="intern" if role_name == "intern" else "full_time",
                    designation="Engineer",
                    joining_date=date(2026, 1, 1),
                )
            )
        return user

    def auth_headers(self, user):
        return {"Authorization": f"Bearer {generate_jwt(user)}"}

    def test_employee_ids_use_the_required_prefix_and_exactly_four_digits(self):
        with patch("Routes.hr_routes.secrets.randbelow", return_value=7):
            self.assertEqual(generate_employee_id(), "EMPY0007")
        for _ in range(10):
            self.assertRegex(generate_employee_id(), re.compile(r"^EMPY\d{4}$"))

    @patch("Routes.hr_routes.send_employee_welcome_email")
    def test_hr_onboarding_generates_id_and_creates_inactive_employee(self, send_email):
        response = self.client.post(
            "/api/admin/hr/employees",
            headers=self.auth_headers(self.admin),
            json={
                "full_name": "Asha Employee",
                "official_email": "asha@example.com",
                "designation": "Developer",
                "employment_type": "full_time",
                "joining_date": "2026-12-01",
                "department": "Engineering",
                "work_mode": "remote",
            },
        )
        self.assertEqual(response.status_code, 201)
        employee = response.get_json()["employee"]
        self.assertRegex(employee["employee_id"], r"^EMPY\d{4}$")
        self.assertFalse(employee["active"])
        self.assertTrue(send_email.called)
        created = User.query.filter_by(email="asha@example.com").one()
        self.assertEqual(created.user_id, employee["employee_id"])
        activation_url = send_email.call_args.args[5]
        raw_token = parse_qs(urlsplit(activation_url).query)["token"][0]
        stored_token = EmployeeActivationToken.query.one()
        self.assertNotEqual(stored_token.token_hash, raw_token)
        activated = self.client.post(
            "/api/employee/auth/activate",
            json={"token": raw_token, "password": "a-very-long-password"},
        )
        self.assertEqual(activated.status_code, 200)
        self.assertTrue(User.query.get(created.id).active)

    def test_employee_login_accepts_employee_id_and_email_but_not_student_users(self):
        employee = self.make_user("EMPY1234", "employee@example.com", "employee")
        student = self.make_user("STUDENT01", "student@example.com", "student", active=True)
        db.session.commit()

        by_id = self.client.post(
            "/api/employee/auth/login",
            json={"identifier": "empy1234", "password": "correct-horse-battery"},
        )
        by_email = self.client.post(
            "/api/employee/auth/login",
            json={"identifier": "EMPLOYEE@example.com", "password": "correct-horse-battery"},
        )
        student_response = self.client.post(
            "/api/employee/auth/login",
            json={"identifier": student.email, "password": "correct-horse-battery"},
        )
        self.assertEqual(by_id.status_code, 200)
        self.assertEqual(by_email.status_code, 200)
        self.assertEqual(by_id.get_json()["user"]["employee_id"], employee.user_id)
        self.assertEqual(student_response.status_code, 401)
        student_dashboard = self.client.get(
            "/api/employee/dashboard",
            headers=self.auth_headers(student),
        )
        self.assertEqual(student_dashboard.status_code, 403)

    def test_employee_can_list_company_announcements(self):
        employee = self.make_user("EMPY1235", "announcements@example.com", "employee")
        db.session.add(HRAnnouncement(title="Company update", message="Office holiday Friday"))
        db.session.commit()

        response = self.client.get(
            "/api/employee/announcements",
            headers=self.auth_headers(employee),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["items"][0]["title"], "Company update")

    def test_inactive_employee_login_is_generic_and_rate_limited(self):
        self.make_user("EMPY2345", "inactive@example.com", "employee", active=False)
        db.session.commit()
        payload = {"identifier": "inactive@example.com", "password": "wrong"}
        responses = [self.client.post("/api/employee/auth/login", json=payload) for _ in range(5)]
        self.assertTrue(all(response.get_json()["error"] != "Account suspended" for response in responses))
        self.assertEqual(responses[-1].status_code, 429)
        self.assertEqual(self.client.post("/api/employee/auth/login", json=payload).status_code, 429)

    def test_check_in_is_unique_per_day_and_history_is_private(self):
        employee = self.make_user("EMPY3456", "first@example.com", "employee")
        other = self.make_user("EMPY4567", "second@example.com", "intern")
        db.session.commit()
        db.session.add(
            EmployeeAttendance(
                user_id=other.id,
                attendance_date=date(2026, 1, 2),
                status="present",
            )
        )
        db.session.commit()
        first = self.client.post(
            "/api/employee/attendance/check-in",
            headers=self.auth_headers(employee),
            json={},
        )
        duplicate = self.client.post(
            "/api/employee/attendance/check-in",
            headers=self.auth_headers(employee),
            json={},
        )
        own_history = self.client.get(
            "/api/employee/attendance/history",
            headers=self.auth_headers(employee),
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(len(own_history.get_json()["items"]), 1)
        self.assertEqual(EmployeeAttendance.query.filter_by(user_id=other.id).count(), 1)
        self.assertNotEqual(own_history.get_json()["items"][0]["date"], "2026-01-02")

    def test_profile_cannot_change_hr_managed_fields(self):
        employee = self.make_user("EMPY5678", "profile@example.com", "employee")
        db.session.commit()
        response = self.client.patch(
            "/api/employee/profile",
            headers=self.auth_headers(employee),
            json={"designation": "Administrator"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(EmployeeProfile.query.filter_by(user_id=employee.id).one().designation, "Engineer")

    def test_admin_can_update_employee_details_and_role_consistently(self):
        employee = self.make_user("EMPY1111", "editable@example.com", "employee")
        manager = self.make_user("EMPY2222", "manager@example.com", "employee")
        db.session.commit()

        response = self.client.patch(
            f"/api/admin/hr/employees/{employee.id}",
            headers=self.auth_headers(self.admin),
            json={
                "official_email": "EDITABLE@EXAMPLE.COM",
                "designation": "Senior Engineer",
                "employment_type": "intern",
                "work_mode": "hybrid",
                "department": "Product",
                "joining_date": "2026-02-01",
                "end_date": "2026-12-31",
                "manager_id": str(manager.id),
                "working_hours": 6.5,
                "monthly_compensation": "1250.50",
                "payment_cycle": "Monthly",
                "personal_email": "personal@example.com",
                "phone": "+91 9876543210",
                "address": "New address",
                "emergency_contact": "Asha 9876543210",
            },
        )

        self.assertEqual(response.status_code, 200)
        updated = response.get_json()["employee"]
        self.assertEqual(updated["email"], "editable@example.com")
        self.assertEqual(updated["department"], "Product")
        self.assertEqual(updated["joining_date"], "2026-02-01")
        self.assertEqual(updated["manager_id"], manager.id)
        self.assertEqual(updated["working_hours"], 6.5)
        self.assertEqual(updated["monthly_compensation"], 1250.5)
        self.assertEqual(updated["address"], "New address")
        self.assertEqual(updated["emergency_contact"], "Asha 9876543210")
        self.assertEqual({role.name for role in employee.roles} & {"employee", "intern"}, {"intern"})

    def test_admin_employee_update_validates_before_applying_any_fields(self):
        employee = self.make_user("EMPY3333", "unchanged@example.com", "employee")
        db.session.commit()
        response = self.client.patch(
            f"/api/admin/hr/employees/{employee.id}",
            headers=self.auth_headers(self.admin),
            json={"designation": "New title", "end_date": "2025-12-31"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(EmployeeProfile.query.filter_by(user_id=employee.id).one().designation, "Engineer")

        unsupported = self.client.patch(
            f"/api/admin/hr/employees/{employee.id}",
            headers=self.auth_headers(self.admin),
            json={"password": "unintended"},
        )
        self.assertEqual(unsupported.status_code, 400)

    def test_admin_employee_update_rejects_duplicate_email_and_self_manager(self):
        employee = self.make_user("EMPY4444", "employee@example.com", "employee")
        other = self.make_user("EMPY5555", "other@example.com", "employee")
        db.session.commit()

        duplicate_email = self.client.patch(
            f"/api/admin/hr/employees/{employee.id}",
            headers=self.auth_headers(self.admin),
            json={"official_email": other.email},
        )
        self.assertEqual(duplicate_email.status_code, 409)

        self_manager = self.client.patch(
            f"/api/admin/hr/employees/{employee.id}",
            headers=self.auth_headers(self.admin),
            json={"manager_id": employee.id},
        )
        self.assertEqual(self_manager.status_code, 400)

    def test_logout_revokes_one_session_and_logout_all_invalidates_every_session(self):
        employee = self.make_user("EMPY9012", "sessions@example.com", "employee")
        db.session.commit()
        token_one = generate_jwt(employee)
        token_two = generate_jwt(employee)
        logout = self.client.post(
            "/api/employee/auth/logout",
            headers={"Authorization": f"Bearer {token_one}"},
        )
        self.assertEqual(logout.status_code, 200)
        rejected_one = self.client.get(
            "/api/employee/profile",
            headers={"Authorization": f"Bearer {token_one}"},
        )
        still_valid = self.client.get(
            "/api/employee/profile",
            headers={"Authorization": f"Bearer {token_two}"},
        )
        self.assertEqual(rejected_one.status_code, 401)
        self.assertEqual(still_valid.status_code, 200)

        invalidated_all = self.client.post(
            "/api/employee/auth/logout-all",
            headers={"Authorization": f"Bearer {token_two}"},
        )
        self.assertEqual(invalidated_all.status_code, 200)
        rejected_two = self.client.get(
            "/api/employee/profile",
            headers={"Authorization": f"Bearer {token_two}"},
        )
        self.assertEqual(rejected_two.status_code, 401)

    def test_leave_request_rejects_overlaps_and_requires_configured_balance(self):
        employee = self.make_user("EMPY6789", "leave@example.com", "employee")
        leave_type = LeaveType(name="Casual Leave")
        db.session.add(leave_type)
        db.session.flush()
        db.session.add(
            EmployeeLeaveBalance(
                user_id=employee.id,
                leave_type_id=leave_type.id,
                entitled_days=5,
                used_days=0,
            )
        )
        db.session.commit()
        headers = self.auth_headers(employee)
        payload = {
            "leave_type_id": leave_type.id,
            "start_date": "2026-12-07",
            "end_date": "2026-12-08",
            "reason": "Personal leave",
        }
        first = self.client.post("/api/employee/leaves", headers=headers, json=payload)
        duplicate = self.client.post("/api/employee/leaves", headers=headers, json=payload)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(duplicate.status_code, 409)

    def test_updating_leave_entitlement_preserves_used_days_when_omitted(self):
        employee = self.make_user("EMPY7890", "balance@example.com", "employee")
        leave_type = LeaveType(name="Personal Leave")
        db.session.add(leave_type)
        db.session.flush()
        balance = EmployeeLeaveBalance(
            user_id=employee.id,
            leave_type_id=leave_type.id,
            entitled_days=5,
            used_days=2,
        )
        db.session.add(balance)
        db.session.commit()

        response = self.client.put(
            "/api/admin/hr/leave-balances",
            headers=self.auth_headers(self.admin),
            json={
                "user_id": employee.id,
                "leave_type_id": leave_type.id,
                "entitled_days": 4,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"entitled_days": 4.0, "used_days": 2.0})
        self.assertEqual(EmployeeLeaveBalance.query.one().used_days, 2)

    def test_half_day_leave_rejects_weekends_and_company_holidays(self):
        employee = self.make_user("EMPY8901", "halfday@example.com", "employee")
        leave_type = LeaveType(name="Casual Leave")
        db.session.add(leave_type)
        db.session.flush()

        next_weekday = date.today() + timedelta(days=14)
        while next_weekday.weekday() >= 5:
            next_weekday += timedelta(days=1)
        weekend = next_weekday + timedelta(days=5 - next_weekday.weekday())
        db.session.add(CompanyHoliday(holiday_date=next_weekday, name="Company holiday"))
        db.session.commit()
        headers = self.auth_headers(employee)

        def request_half_day(day):
            return self.client.post(
                "/api/employee/leaves",
                headers=headers,
                json={
                    "leave_type_id": leave_type.id,
                    "start_date": day.isoformat(),
                    "end_date": day.isoformat(),
                    "half_day": True,
                    "reason": "Personal appointment",
                },
            )

        holiday_response = request_half_day(next_weekday)
        weekend_response = request_half_day(weekend)

        self.assertEqual(holiday_response.status_code, 400)
        self.assertEqual(weekend_response.status_code, 400)
        self.assertEqual(EmployeeLeaveRequest.query.count(), 0)

    def test_hr_department_and_leave_type_names_are_case_insensitive_duplicates(self):
        department = self.client.post(
            "/api/admin/hr/departments",
            headers=self.auth_headers(self.admin),
            json={"name": "Human Resources"},
        )
        duplicate_department = self.client.post(
            "/api/admin/hr/departments",
            headers=self.auth_headers(self.admin),
            json={"name": "human resources"},
        )
        leave_type = self.client.post(
            "/api/admin/hr/leave-types",
            headers=self.auth_headers(self.admin),
            json={"name": "Casual Leave"},
        )
        duplicate_leave_type = self.client.post(
            "/api/admin/hr/leave-types",
            headers=self.auth_headers(self.admin),
            json={"name": "casual leave"},
        )

        self.assertEqual(department.status_code, 201)
        self.assertEqual(duplicate_department.status_code, 409)
        self.assertEqual(leave_type.status_code, 201)
        self.assertEqual(duplicate_leave_type.status_code, 409)


if __name__ == "__main__":
    unittest.main()
