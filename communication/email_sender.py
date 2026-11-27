from flask import current_app
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os
from dotenv import load_dotenv
from html import escape

load_dotenv()

def send_plain_email(to_email, subject, body):
    EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD")

    if not EMAIL_HOST_USER or not EMAIL_HOST_PASSWORD:
        raise Exception("Email credentials are not set in environment variables")

    msg = MIMEMultipart()
    msg["From"] = EMAIL_HOST_USER
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(EMAIL_HOST_USER, EMAIL_HOST_PASSWORD)
        smtp.send_message(msg)


def send_reset_code_email(to_email, reset_code):
    subject = "Your Password Reset Code"

    body = f"""
Hello,

Your password reset code is:

{reset_code}

This code is valid for 10 minutes.

Regards,
Educational Society Team
"""

    send_plain_email(to_email, subject, body)


# ✅ NEW FUNCTION: Send Email OTP
def send_email_verification_otp(to_email, otp):
    subject = "Email Verification OTP"

    body = f"""
Hello,

Your email verification OTP is:

{otp}

⏳ This OTP is valid for 5 minutes.

If you did not request this, please ignore this email.

Regards,
Educational Society Team
"""

    send_plain_email(to_email, subject, body)


def send_course_enrollment_email(to_email, student_name, course_title, enrollment_date=None):
    subject = f"Enrollment Confirmed - {course_title}"
    body = f"""
Hello {student_name or 'Student'},

Your enrollment is confirmed for:
Course: {course_title}
Enrollment date: {enrollment_date or 'N/A'}

You can now access course content, assignments, and tests from your dashboard.

Regards,
Educational Society Team
"""
    send_plain_email(to_email, subject, body)


def send_assignment_added_email(to_email, student_name, course_title, assignment_title, week_title=None, due_date=None):
    subject = f"New Assignment Added - {course_title}"
    body = f"""
Hello {student_name or 'Student'},

A new assignment has been added to your enrolled course.
Course: {course_title}
Week: {week_title or 'N/A'}
Assignment: {assignment_title}
Due date: {due_date or 'Not set'}

Please login to your student dashboard and complete it before the deadline.

Regards,
Educational Society Team
"""
    send_plain_email(to_email, subject, body)


def send_test_created_email(to_email, student_name, course_title, test_title, week_title=None, due_date=None):
    subject = f"New Test Available - {course_title}"
    body = f"""
Hello {student_name or 'Student'},

A new test has been created for your enrolled course.
Course: {course_title}
Week: {week_title or 'General'}
Test: {test_title}
Due date: {due_date or 'Not set'}

Please attempt the test from your Student Tests page before the due date.

Regards,
Educational Society Team
"""
    send_plain_email(to_email, subject, body)


def send_test_result_email(to_email, student_name, course_title, test_title, score=None, max_score=None):
    subject = f"Test Result Update - {test_title}"

    body = f"""
Hello {student_name or 'Student'},

Your test answers have been submitted successfully.
Course: {course_title or 'N/A'}
Test: {test_title}
"""
    body += """
Please login to your dashboard to view detailed result analysis after the results are available.

Regards,
Educational Society Team
"""
    send_plain_email(to_email, subject, body)


def send_week_added_email(to_email, student_name, course_title, week_number, week_title):
    subject = f"New Week Added - {course_title}"
    body = f"""
Hello {student_name or 'Student'},

New content is now available in your enrolled course.
Course: {course_title}
Week: Week {week_number} - {week_title}

Login to your dashboard to access new videos, notes, assignments, and tests.

Regards,
Educational Society Team
"""
    send_plain_email(to_email, subject, body)


def send_query_resolution_email(to_email, person_name, query_status, response_text):
    subject = "Support Query Update"
    body = f"""
Hello {person_name or 'Student'},

Your support query has been updated.
Status: {query_status}

Resolution message:
{response_text}

If you need more help, please raise a new query from the support section.

Regards,
Educational Society Team
"""
    send_plain_email(to_email, subject, body)


def send_notification_email(to_email, recipient_name, title, message, notification_type="info"):
    subject = f"New Notification - {title}"
    body = f"""
Hello {recipient_name or 'Student'},

You have a new notification.

Title: {title}
Type: {notification_type}

Message:
{message}

Please login to your dashboard to view the full notification details.

Regards,
Educational Society Team
"""
    send_plain_email(to_email, subject, body)


def send_bootcamp_confirmation_email(to_email, student_name, bootcamp_name, registration_number, start_date, whatsapp_link=None):
    subject = "Registration Confirmed – Free 7 Days Coding Bootcamp | Educational Society"
    safe_name = escape(student_name or "Student")
    safe_bootcamp = escape(bootcamp_name or "Free 7 Days Coding Bootcamp")
    safe_number = escape(registration_number)
    safe_start = escape(str(start_date) if start_date else "To be announced")
    whatsapp_html = ""
    if whatsapp_link:
        whatsapp_html = f'<p><a href="{escape(whatsapp_link)}" style="color:#2563eb">Join our official WhatsApp community</a></p>'

    html_body = f"""
<!doctype html>
<html>
<body style="margin:0;background:#f3f6fb;font-family:Arial,sans-serif;color:#172033">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:32px 12px">
<tr><td align="center">
<table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;background:#fff;border-radius:16px;overflow:hidden">
<tr><td style="padding:28px;background:#0f172a;color:#fff">
<strong style="font-size:20px">Educational Society</strong>
</td></tr>
<tr><td style="padding:32px">
<h1 style="margin-top:0;color:#0f172a">Registration Confirmed!</h1>
<p>Dear {safe_name},</p>
<p>Congratulations! Your registration for the <strong>{safe_bootcamp}</strong> by Educational Society has been successfully completed.</p>
<table role="presentation" width="100%" style="background:#eef6ff;border-radius:12px;padding:16px">
<tr><td><strong>Registration ID:</strong> {safe_number}</td></tr>
<tr><td><strong>Start Date:</strong> {safe_start}</td></tr>
<tr><td><strong>Duration:</strong> 7 Days</td></tr>
<tr><td><strong>Mode:</strong> Online</td></tr>
<tr><td><strong>Registration Fee:</strong> FREE</td></tr>
</table>
{whatsapp_html}
<p>We look forward to seeing you at the bootcamp!</p>
<p>Team Educational Society</p>
<p><a href="https://educationalsociety.in" style="color:#2563eb">https://educationalsociety.in</a></p>
</td></tr>
</table>
</td></tr></table>
</body>
</html>
"""

    EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD")
    if not EMAIL_HOST_USER or not EMAIL_HOST_PASSWORD:
        raise Exception("Email credentials are not set in environment variables")

    msg = MIMEMultipart("alternative")
    msg["From"] = EMAIL_HOST_USER
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(EMAIL_HOST_USER, EMAIL_HOST_PASSWORD)
        smtp.send_message(msg)
