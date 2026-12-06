"""Educational Society transactional email service (Flask + Resend)."""

import os
from html import escape
from urllib.parse import urlsplit

import resend
from flask import current_app, has_app_context


class EmailDeliveryError(Exception):
    """Raised when a transactional email cannot be sent."""


def _setting(name, default=None):
    if has_app_context():
        return current_app.config.get(name, os.getenv(name, default))
    return os.getenv(name, default)


def _e(value):
    return escape(str(value), quote=True)


def _url(value):
    try:
        parsed = urlsplit(str(value or ""))
    except ValueError:
        return None

    if (
        parsed.scheme == "https"
        and parsed.hostname
        and not parsed.username
        and not parsed.password
    ):
        return str(value)
    return None


def _site():
    return _url(_setting("EMAIL_WEBSITE_URL")) or "https://educationalsociety.in"


def _destination(key):
    return _url(_setting(key)) or _site()


THEMES = {
    "blue": ("#1d4ed8", "#eff6ff"),
    "green": ("#047857", "#ecfdf5"),
    "orange": ("#b45309", "#fffbeb"),
    "purple": ("#6d28d9", "#f5f3ff"),
    "indigo": ("#4338ca", "#eef2ff"),
    "teal": ("#0f766e", "#f0fdfa"),
    "red": ("#b91c1c", "#fef2f2"),
}


def _paragraphs(body):
    paragraphs = []
    for paragraph in str(body).split("\n\n"):
        if paragraph.strip():
            text = _e(paragraph).replace("\n", "<br>")
            paragraphs.append(
                '<p style="margin:0 0 18px;font-size:15px;line-height:1.75;'
                f'color:#334155">{text}</p>'
            )
    return "".join(paragraphs)


def _render(
    title,
    body,
    *,
    category="Account update",
    theme="blue",
    details=(),
    otp=None,
    note=None,
    actions=(),
    security=False,
):
    accent, tint = THEMES.get(theme, THEMES["blue"])
    rows = "".join(
        (
            '<tr><td style="padding:12px 16px;border-bottom:1px solid #e2e8f0;'
            f'font-size:13px;color:#64748b;vertical-align:top">{_e(label)}</td>'
            '<td style="padding:12px 16px;border-bottom:1px solid #e2e8f0;'
            f'font-size:14px;font-weight:bold;color:#0f172a;word-break:break-word">'
            f"{_e(value)}</td></tr>"
        )
        for label, value in details
    )
    detail_html = ""
    if rows:
        detail_html = (
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
            'style="background:#f8fafc;border:1px solid #e2e8f0;'
            f'border-radius:10px;margin:8px 0 24px">{rows}</table>'
        )

    otp_html = ""
    if otp is not None:
        otp_html = f"""
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
          style="margin:8px 0 24px;background:{tint};border:1px solid {accent};border-radius:12px">
          <tr><td align="center" style="padding:24px 8px">
            <div style="font-size:11px;font-weight:bold;letter-spacing:2px;color:{accent}">
              ONE-TIME VERIFICATION CODE
            </div>
            <div style="font-family:Consolas,monospace;font-size:34px;letter-spacing:5px;
              font-weight:bold;color:{accent};padding:14px 0">{_e(otp)}</div>
            <div style="font-size:13px;color:#475569">
              Valid for {_e(_otp_validity_text())}
            </div>
          </td></tr>
        </table>
        """

    note_html = ""
    if note:
        note_html = (
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
            f'style="margin:16px 0;background:{tint}"><tr><td '
            f'style="padding:16px;border-left:3px solid {accent};font-size:13px;'
            f'line-height:1.7;color:#334155">{_e(note)}</td></tr></table>'
        )

    button_html = []
    for label, raw_url in actions:
        url = _url(raw_url)
        if url:
            button_html.append(
                '<table role="presentation" cellspacing="0" cellpadding="0" '
                'style="margin:0 0 14px"><tr>'
                f'<td bgcolor="{accent}" style="border-radius:8px">'
                f'<a href="{_e(url)}" style="display:inline-block;padding:14px 24px;'
                f'color:#ffffff;font-size:14px;font-weight:bold;text-decoration:none">'
                f"{_e(label)}</a></td></tr></table>"
            )
    buttons = "".join(button_html)

    logo = _url(_setting("EMAIL_LOGO_URL"))
    logo_html = ""
    if logo and not security:
        logo_html = (
            f'<img src="{_e(logo)}" width="44" alt="" '
            'style="display:block;width:44px;height:auto;margin-bottom:12px">'
        )

    footer_link = ""
    if not security:
        footer_link = (
            f'<a href="{_e(_site())}" style="color:#475569">'
            "educationalsociety.in</a><br>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{_e(title)}</title>
</head>
<body style="margin:0;padding:0;background:#eef2f7;font-family:Arial,Helvetica,sans-serif;
  -webkit-text-size-adjust:100%">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all">
    {_e(title)} | Educational Society
  </div>
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" bgcolor="#eef2f7">
    <tr><td align="center" style="padding:28px 12px">
      <!--[if mso]><table role="presentation" width="600"><tr><td><![endif]-->
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
        style="max-width:600px;background:#ffffff;border:1px solid #dbe3ef;
          border-radius:16px;overflow:hidden">
        <tr><td bgcolor="#101d38"
          style="padding:28px;color:#ffffff;border-top:5px solid {accent}">
          {logo_html}
          <div style="font-size:22px;font-weight:bold;letter-spacing:-.4px">
            Educational Society
          </div>
          <div style="font-size:12px;color:#cbd5e1;margin-top:7px">Learn. Build. Grow.</div>
        </td></tr>
        <tr><td style="padding:32px 28px 24px">
          <span style="display:inline-block;background:{tint};color:{accent};padding:7px 12px;
            border-radius:6px;font-size:11px;font-weight:bold;letter-spacing:1px;
            text-transform:uppercase">{_e(category)}</span>
          <h1 style="font-size:27px;line-height:1.3;color:#0f172a;margin:18px 0 22px">
            {_e(title)}
          </h1>
          {_paragraphs(body)}
          {otp_html}
          {detail_html}
          {note_html}
          {buttons}
          <p style="font-size:14px;line-height:1.6;color:#475569;margin:24px 0 0">
            Regards,<br>
            <strong style="color:#0f172a">Educational Society Team</strong>
          </p>
        </td></tr>
        <tr><td bgcolor="#f8fafc"
          style="padding:22px 28px;border-top:1px solid #e2e8f0;text-align:center;
            font-size:12px;line-height:1.8;color:#64748b">
          <strong>Educational Society</strong><br>
          {footer_link}
          This is an automated transactional email.
        </td></tr>
      </table>
      <!--[if mso]></td></tr></table><![endif]-->
    </td></tr>
  </table>
</body>
</html>"""


def _branded_html(subject, body, otp=None):
    if otp is not None:
        body = body.replace(f"\n\n{otp}\n\n", "\n\n")
    return _render(subject, body, otp=otp, security=otp is not None)


def _send_email(to_email, subject, text_body, html_body=None):
    api_key = _setting("RESEND_API_KEY")
    address = _setting("EMAIL_FROM", "noreply@notify.educationalsociety.in")
    name = _setting("EMAIL_FROM_NAME", "Educational Society")
    if not api_key or not address or not name:
        raise EmailDeliveryError("Email provider configuration is incomplete")

    resend.api_key = api_key
    try:
        resend.Emails.send(
            {
                "from": f"{name} <{address}>",
                "to": [to_email],
                "subject": subject,
                "text": text_body,
                "html": html_body or _branded_html(subject, text_body),
            }
        )
    except Exception:
        raise EmailDeliveryError("Transactional email delivery failed") from None


def _send_branded_email(to_email, subject, body, **template_options):
    html_body = _render(subject, body, **template_options)
    _send_email(to_email, subject, body, html_body)


def _otp_validity_text():
    return f"{_setting('OTP_EXPIRY_MINUTES', 5)} minutes"


def send_plain_email(to_email, subject, body):
    _send_email(to_email, subject, body)


def send_reset_code_email(to_email, reset_code):
    subject = "Your password reset code"
    body = (
        "Use the code below to reset your Educational Society password.\n\n"
        f"{reset_code}\n\n"
        f"This code expires in {_otp_validity_text()}. If you did not request a reset, "
        "you can ignore this email."
    )
    _send_email(to_email, subject, body, _branded_html(subject, body, reset_code))


def send_email_verification_otp(to_email, otp):
    subject = "Verify your email address"
    body = (
        "Use the code below to verify your email address.\n\n"
        f"{otp}\n\n"
        f"This code expires in {_otp_validity_text()}. If you did not request this code, "
        "you can ignore this email."
    )
    _send_email(to_email, subject, body, _branded_html(subject, body, otp))


def send_welcome_email(to_email, first_name=None):
    subject = "Welcome to Educational Society"
    body = (
        f"Hello {first_name or 'there'},\n\n"
        "Your Educational Society account is ready. Sign in to explore your dashboard "
        "and continue your learning journey."
    )
    _send_branded_email(
        to_email,
        subject,
        body,
        category="Welcome",
        theme="green",
        actions=(("Open your account", _destination("EMAIL_LOGIN_URL")),),
    )


def send_employee_welcome_email(
    to_email,
    employee_name,
    employee_id,
    designation,
    joining_date,
    activation_url,
    login_url,
):
    subject = "Your Educational Society employee account"
    body = (
        f"Hello {employee_name},\n\n"
        "Your employee portal account has been created. Use the secure link below "
        "to set your password and activate your account. This link expires in 24 hours."
    )
    _send_branded_email(
        to_email,
        subject,
        body,
        category="Employee onboarding",
        theme="indigo",
        details=(
            ("Employee ID", employee_id),
            ("Designation", designation),
            ("Joining date", joining_date),
        ),
        actions=(
            ("Set up your account", activation_url),
            ("Employee portal login", login_url),
        ),
        security=True,
    )


def send_password_reset_confirmation_email(to_email):
    subject = "Your password was reset"
    body = (
        "Your Educational Society password was changed successfully.\n\n"
        "If you did not make this change, contact Educational Society support immediately."
    )
    _send_branded_email(
        to_email,
        subject,
        body,
        category="Security notice",
        theme="orange",
        security=True,
    )


def send_course_enrollment_email(
    to_email, student_name, course_title, enrollment_date=None
):
    subject = f"Enrollment confirmed - {course_title}"
    body = (
        f"Hello {student_name or 'Student'},\n\n"
        "Your enrollment is confirmed. You can now access course content, "
        "assignments, and tests from your dashboard."
    )
    _send_branded_email(
        to_email,
        subject,
        body,
        category="Course enrollment",
        theme="green",
        details=(
            ("Course", course_title),
            ("Enrollment date", enrollment_date or "N/A"),
        ),
        actions=(("Open your account", _destination("EMAIL_STUDENT_DASHBOARD_URL")),),
    )


def send_assignment_added_email(
    to_email,
    student_name,
    course_title,
    assignment_title,
    week_title=None,
    due_date=None,
):
    subject = f"New assignment - {course_title}"
    body = (
        f"Hello {student_name or 'Student'},\n\n"
        "A new assignment has been added to your enrolled course. "
        "Please sign in to your dashboard to review and complete it."
    )
    _send_branded_email(
        to_email,
        subject,
        body,
        category="New assignment",
        theme="purple",
        details=(
            ("Course", course_title),
            ("Week", week_title or "N/A"),
            ("Assignment", assignment_title),
            ("Due date", due_date or "Not set"),
        ),
        actions=(("Open your account", _destination("EMAIL_STUDENT_DASHBOARD_URL")),),
    )


def send_test_created_email(
    to_email,
    student_name,
    course_title,
    test_title,
    week_title=None,
    due_date=None,
):
    subject = f"New test available - {course_title}"
    body = (
        f"Hello {student_name or 'Student'},\n\n"
        "A new test is available in your enrolled course. "
        "Please sign in to your dashboard to review the details."
    )
    _send_branded_email(
        to_email,
        subject,
        body,
        category="New test",
        theme="indigo",
        details=(
            ("Course", course_title),
            ("Week", week_title or "General"),
            ("Test", test_title),
            ("Due date", due_date or "Not set"),
        ),
        actions=(("Open your account", _destination("EMAIL_STUDENT_DASHBOARD_URL")),),
    )


def send_test_result_email(
    to_email,
    student_name,
    course_title,
    test_title,
    score=None,
    max_score=None,
):
    subject = f"Test result update - {test_title}"
    body = (
        f"Hello {student_name or 'Student'},\n\n"
        "Your test answers have been submitted successfully. "
        "Sign in to your dashboard to view the detailed results."
    )
    details = [
        ("Course", course_title or "N/A"),
        ("Test", test_title),
    ]
    if score is not None:
        details.append(("Score", f"{score}/{max_score}" if max_score is not None else score))

    _send_branded_email(
        to_email,
        subject,
        body,
        category="Test result",
        theme="blue",
        details=details,
        actions=(("Open your account", _destination("EMAIL_STUDENT_DASHBOARD_URL")),),
    )


def send_week_added_email(
    to_email, student_name, course_title, week_number, week_title
):
    subject = f"New course week - {course_title}"
    body = (
        f"Hello {student_name or 'Student'},\n\n"
        "New content is available in your enrolled course. Sign in to your dashboard "
        "to access the latest videos, notes, assignments, and tests."
    )
    _send_branded_email(
        to_email,
        subject,
        body,
        category="New course content",
        theme="teal",
        details=(
            ("Course", course_title),
            ("Week", f"Week {week_number} - {week_title}"),
        ),
        actions=(("Open your account", _destination("EMAIL_STUDENT_DASHBOARD_URL")),),
    )


def send_query_resolution_email(
    to_email, person_name, query_status, response_text
):
    subject = "Support query update"
    body = (
        f"Hello {person_name or 'Student'},\n\n"
        "Your support query has been updated. See the latest status and response below."
    )
    _send_branded_email(
        to_email,
        subject,
        body,
        category="Support update",
        theme="blue",
        details=(("Status", query_status),),
        note=response_text,
        actions=(("Visit Educational Society", _site()),),
    )


def send_notification_email(
    to_email,
    recipient_name,
    title,
    message,
    notification_type="info",
):
    subject = f"New notification - {title}"
    body = (
        f"Hello {recipient_name or 'Student'},\n\n"
        "You have a new notification. Sign in to your dashboard to view more details."
    )
    _send_branded_email(
        to_email,
        subject,
        body,
        category=f"Notification: {notification_type}",
        theme="blue",
        details=(("Title", title),),
        note=message,
        actions=(("Open your account", _destination("EMAIL_STUDENT_DASHBOARD_URL")),),
    )


def send_bootcamp_confirmation_email(
    to_email,
    student_name,
    bootcamp_name,
    registration_number,
    start_date,
    whatsapp_link=None,
):
    subject = f"Registration confirmed - {bootcamp_name}"
    body = (
        f"Hello {student_name or 'Student'},\n\n"
        f"Your registration for {bootcamp_name or 'Free 7 Days Coding Bootcamp'} "
        "is confirmed. We look forward to seeing you there."
    )
    details = (
        ("Registration ID", registration_number or "N/A"),
        ("Start date", start_date or "To be announced"),
        ("Duration", "7 days"),
        ("Mode", "Online"),
    )
    actions = ()
    if whatsapp_link:
        actions = (("Join the WhatsApp community", whatsapp_link),)

    _send_branded_email(
        to_email,
        subject,
        body,
        category="Bootcamp registration",
        theme="teal",
        details=details,
        actions=actions,
    )
