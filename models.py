from flask_sqlalchemy import SQLAlchemy
from flask_security import UserMixin, RoleMixin
from datetime import datetime, timezone

db = SQLAlchemy()


# -------------------------
# USER & AUTH MODELS
# -------------------------

class User(db.Model, UserMixin):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(8), unique=True, nullable=False)

    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50))

    email = db.Column(db.String(150), unique=True, nullable=False)
    is_email_verified = db.Column(db.Boolean, default=False)

    fs_uniquifier = db.Column(db.String(64), unique=True, nullable=False)

    mobile_no = db.Column(db.String(15))
    alternate_mobile_no = db.Column(db.String(15))

    is_mobile_verified = db.Column(db.Boolean, default=False)

    password = db.Column(db.String(200), nullable=False)

    country = db.Column(db.String(50), default='India')
    state = db.Column(db.String(50))
    city = db.Column(db.String(50))
    location = db.Column(db.String(100))
    pincode = db.Column(db.String(10))

    gender = db.Column(db.String(10))
    dob = db.Column(db.Date)

    id_card_type = db.Column(db.String(50))
    id_no = db.Column(db.String(50))

    parent_name = db.Column(db.String(100))
    parent_relation = db.Column(db.String(100))

    mode_of_communication = db.Column(db.String(50))

    joining_date = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    active = db.Column(db.Boolean, nullable=False)

    profile_picture = db.Column(db.String(200))

    roles = db.relationship(
        'Role',
        secondary='users_roles',
        backref=db.backref('users', lazy=True)
    )


class Role(db.Model, RoleMixin):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    description = db.Column(db.String(255))


class UsersRoles(db.Model):
    __tablename__ = "users_roles"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete="CASCADE"))
    role_id = db.Column(db.Integer, db.ForeignKey('roles.id', ondelete="CASCADE"))


# -------------------------
# QUERY MODEL
# -------------------------

class QueryModel(db.Model):
    __tablename__ = 'queries'

    id = db.Column(db.Integer, primary_key=True)

    person_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    issue_type = db.Column(db.String(100), nullable=True)

    query_text = db.Column(db.String(1000), nullable=False)

    raised_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    is_resolved = db.Column(db.Boolean, default=False)

    status = db.Column(db.String(50), default='open')

    response_text = db.Column(db.String(1000))
    response_at = db.Column(db.DateTime)

    responded_by = db.Column(db.String(100))


# -------------------------
# EMAIL OTP
# -------------------------

class EmailOTP(db.Model):
    __tablename__ = "email_otps"
    __table_args__ = (
        db.UniqueConstraint("email", "purpose", name="uq_email_otp_email_purpose"),
    )

    id = db.Column(db.Integer, primary_key=True)

    email = db.Column(db.String(255), nullable=False)
    purpose = db.Column(db.String(30), nullable=False)
    otp_hash = db.Column(db.String(64))
    expires_at = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    last_sent_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    generation_window_started_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    generation_count = db.Column(db.Integer, nullable=False, default=1)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    verified_at = db.Column(db.DateTime)


class MobileOTP(db.Model):
    __tablename__ = "mobile_otps"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete="CASCADE"), nullable=False)

    mobile_no = db.Column(db.String(15), nullable=False)

    otp = db.Column(db.String(6), nullable=False)

    expires_at = db.Column(db.DateTime, nullable=False)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    user = db.relationship('User', backref=db.backref('mobile_otps', lazy=True, cascade="all, delete-orphan"))


# -------------------------
# NOTIFICATIONS
# -------------------------

class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)

    title = db.Column(db.String(255), nullable=False)

    message = db.Column(db.Text, nullable=False)

    type = db.Column(db.String(50))

    is_global = db.Column(db.Boolean, default=False)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )


class UserNotification(db.Model):
    __tablename__ = "user_notifications"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    notification_id = db.Column(
        db.Integer,
        db.ForeignKey("notifications.id", ondelete="CASCADE"),
        nullable=False
    )

    is_read = db.Column(db.Boolean, default=False)

    read_at = db.Column(db.DateTime)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    user = db.relationship("User", backref=db.backref("notifications", lazy=True, cascade="all, delete-orphan"))

    notification = db.relationship("Notification")


# -------------------------
# COURSE SYSTEM
# -------------------------

class Course(db.Model):
    __tablename__ = "courses"

    id = db.Column(db.Integer, primary_key=True)

    course_code = db.Column(db.String(20), unique=True, nullable=False)

    title = db.Column(db.String(150), nullable=False)

    class_level = db.Column(db.String(50))
    subject = db.Column(db.String(100))

    description = db.Column(db.Text)

    duration_months = db.Column(db.Integer)

    fee = db.Column(db.Numeric(10, 2), nullable=False)

    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)

    is_active = db.Column(db.Boolean, default=True)

    picture = db.Column(db.String(255))

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )


class Enrollment(db.Model):
    __tablename__ = "enrollments"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"))

    course_id = db.Column(db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"))
    
    course_term = db.Column(db.String(50), nullable=True)  # e.g., "Fall 2024", "Spring 2025"
    term_start_date = db.Column(db.Date, nullable=True)
    term_end_date = db.Column(db.Date, nullable=True)

    payment_id = db.Column(db.String(120))

    payment_status = db.Column(db.String(20), default="pending")
    amount_paid = db.Column(db.Numeric(10, 2), default=0.00)
    refund_status = db.Column(db.String(20), default="not_requested")

    enrollment_status = db.Column(db.String(20), default="active")

    enrollment_date = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    student = db.relationship("User", backref=db.backref("enrollments", lazy=True, cascade="all, delete-orphan"))

    course = db.relationship("Course", backref=db.backref("enrollments", lazy=True, cascade="all, delete-orphan"))


# -------------------------
# COURSE STRUCTURE
# -------------------------

class Week(db.Model):
    __tablename__ = "weeks"

    id = db.Column(db.Integer, primary_key=True)

    course_id = db.Column(db.Integer, db.ForeignKey('courses.id', ondelete="CASCADE"))

    week_number = db.Column(db.Integer)

    title = db.Column(db.String(200))
    description = db.Column(db.Text, nullable=True)
    active_status = db.Column(db.Boolean, default=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    course = db.relationship("Course", backref=db.backref("weeks", lazy=True, cascade="all, delete-orphan"))


class Video(db.Model):
    __tablename__ = "videos"

    id = db.Column(db.Integer, primary_key=True)

    week_id = db.Column(db.Integer, db.ForeignKey('weeks.id', ondelete="CASCADE"))

    title = db.Column(db.String(200))

    video_key = db.Column(db.String(50))

    url = db.Column(db.String(500))

    duration = db.Column(db.Integer)

    order_index = db.Column(db.Integer, default=0)
    active_status = db.Column(db.Boolean, default=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    week = db.relationship("Week", backref=db.backref("videos", lazy=True, cascade="all, delete-orphan"))


class Note(db.Model):
    __tablename__ = "notes"

    id = db.Column(db.Integer, primary_key=True)

    week_id = db.Column(db.Integer, db.ForeignKey('weeks.id', ondelete="CASCADE"))

    title = db.Column(db.String(200))

    file_url = db.Column(db.String(500))

    description = db.Column(db.Text)

    order_index = db.Column(db.Integer, default=0)
    active_status = db.Column(db.Boolean, default=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    week = db.relationship("Week", backref=db.backref("notes", lazy=True, cascade="all, delete-orphan"))


# -------------------------
# ASSIGNMENT
# -------------------------

class Assignment(db.Model):
    __tablename__ = "assignments"

    id = db.Column(db.Integer, primary_key=True)

    course_id = db.Column(db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"))
    week_id = db.Column(db.Integer, db.ForeignKey("weeks.id", ondelete="CASCADE"))

    title = db.Column(db.String(150))

    description = db.Column(db.Text)

    due_date = db.Column(db.DateTime)
    total_points = db.Column(db.Integer)
    active_status = db.Column(db.Boolean, default=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )
    order_index = db.Column(db.Integer, default=0)

    course = db.relationship("Course", backref=db.backref("assignments", lazy=True, cascade="all, delete-orphan"))
    week = db.relationship("Week", backref=db.backref("assignments", lazy=True, cascade="all, delete-orphan"))


# -------------------------
# TEST SYSTEM
# -------------------------

class Test(db.Model):
    __tablename__ = "tests"

    id = db.Column(db.Integer, primary_key=True)

    course_id = db.Column(db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"))
    week_id = db.Column(db.Integer, db.ForeignKey("weeks.id", ondelete="CASCADE"))

    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)

    test_scope = db.Column(db.String(20), default='week')
    # week | full_length

    duration_minutes = db.Column(db.Integer, default=60)
    start_at = db.Column(db.DateTime)
    due_date = db.Column(db.DateTime)
    total_marks = db.Column(db.Integer, default=0)

    max_attempts = db.Column(db.Integer, default=1)
    passcode = db.Column(db.String(40))
    shuffle_questions = db.Column(db.Boolean, default=True)
    shuffle_options = db.Column(db.Boolean, default=True)
    require_fullscreen = db.Column(db.Boolean, default=True)
    prevent_tab_switch = db.Column(db.Boolean, default=True)

    is_active = db.Column(db.Boolean, default=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    course = db.relationship("Course", backref=db.backref("tests", lazy=True, cascade="all, delete-orphan"))
    week = db.relationship("Week", backref=db.backref("tests", lazy=True, cascade="all, delete-orphan"))


class TestQuestion(db.Model):
    __tablename__ = "test_questions"

    id = db.Column(db.Integer, primary_key=True)

    test_id = db.Column(
        db.Integer,
        db.ForeignKey("tests.id", ondelete="CASCADE")
    )

    question_text = db.Column(db.Text, nullable=False)
    question_type = db.Column(db.String(20))
    marks = db.Column(db.Integer, default=1)
    order_index = db.Column(db.Integer, default=0)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    test = db.relationship("Test", backref=db.backref("questions", lazy=True, cascade="all, delete-orphan"))


class TestQuestionOption(db.Model):
    __tablename__ = "test_question_options"

    id = db.Column(db.Integer, primary_key=True)

    question_id = db.Column(
        db.Integer,
        db.ForeignKey("test_questions.id", ondelete="CASCADE")
    )

    option_text = db.Column(db.String(500))
    is_correct = db.Column(db.Boolean, default=False)

    question = db.relationship("TestQuestion", backref=db.backref("options", lazy=True, cascade="all, delete-orphan"))


class TestFillBlankAnswer(db.Model):
    __tablename__ = "test_fill_blank_answers"

    id = db.Column(db.Integer, primary_key=True)

    question_id = db.Column(
        db.Integer,
        db.ForeignKey("test_questions.id", ondelete="CASCADE")
    )

    correct_answer = db.Column(db.String(255))

    question = db.relationship("TestQuestion", backref=db.backref("blank_answers", lazy=True, cascade="all, delete-orphan"))


class TestSubmission(db.Model):
    __tablename__ = "test_submissions"

    id = db.Column(db.Integer, primary_key=True)

    test_id = db.Column(db.Integer, db.ForeignKey("tests.id", ondelete="CASCADE"))
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"))

    attempt_no = db.Column(db.Integer, default=1)
    status = db.Column(db.String(20), default="submitted")
    score = db.Column(db.Float, default=0)
    max_score = db.Column(db.Float, default=0)

    answers_json = db.Column(db.Text)

    started_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    submitted_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    ended_at = db.Column(db.DateTime(timezone=True))

    test = db.relationship("Test", backref=db.backref("submissions", lazy=True, cascade="all, delete-orphan"))
    student = db.relationship("User")


# -------------------------
# QUESTION SYSTEM
# -------------------------

class Question(db.Model):
    __tablename__ = "questions"

    id = db.Column(db.Integer, primary_key=True)

    assignment_id = db.Column(
        db.Integer,
        db.ForeignKey("assignments.id", ondelete="CASCADE")
    )

    question_text = db.Column(db.Text, nullable=False)

    question_type = db.Column(db.String(20))
    # mcq
    # multiple_select
    # fill_blank

    marks = db.Column(db.Integer, default=1)

    order_index = db.Column(db.Integer, default=0)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    assignment = db.relationship("Assignment", backref=db.backref("questions", lazy=True, cascade="all, delete-orphan"))


class QuestionOption(db.Model):
    __tablename__ = "question_options"

    id = db.Column(db.Integer, primary_key=True)

    question_id = db.Column(
        db.Integer,
        db.ForeignKey("questions.id", ondelete="CASCADE")
    )

    option_text = db.Column(db.String(500))

    is_correct = db.Column(db.Boolean, default=False)

    question = db.relationship("Question", backref=db.backref("options", lazy=True, cascade="all, delete-orphan"))


class FillBlankAnswer(db.Model):
    __tablename__ = "fill_blank_answers"

    id = db.Column(db.Integer, primary_key=True)

    question_id = db.Column(
        db.Integer,
        db.ForeignKey("questions.id", ondelete="CASCADE")
    )

    correct_answer = db.Column(db.String(255))

    question = db.relationship("Question", backref=db.backref("blank_answers", lazy=True, cascade="all, delete-orphan"))


# -------------------------
# STUDENT ANSWERS
# -------------------------

class StudentAnswer(db.Model):
    __tablename__ = "student_answers"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"))

    question_id = db.Column(db.Integer, db.ForeignKey("questions.id", ondelete="CASCADE"))

    selected_option_id = db.Column(
        db.Integer,
        db.ForeignKey("question_options.id", ondelete="CASCADE")
    )

    text_answer = db.Column(db.String(500))

    marks_obtained = db.Column(db.Float, default=0.0)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    student = db.relationship("User", backref=db.backref("answers", lazy=True, cascade="all, delete-orphan"))

    question = db.relationship("Question")

    option = db.relationship("QuestionOption")

class AssignmentSubmission(db.Model):
    __tablename__ = "assignment_submissions"

    id = db.Column(db.Integer, primary_key=True)

    assignment_id = db.Column(db.Integer, db.ForeignKey("assignments.id", ondelete="CASCADE"))
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"))

    submitted_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )
    
    score = db.Column(db.Float, default=0.0)
    total_possible = db.Column(db.Float, default=0.0)
    percentage = db.Column(db.Float, default=0.0)
    is_graded = db.Column(db.Boolean, default=False)
    graded_at = db.Column(db.DateTime(timezone=True))
    graded_by = db.Column(db.Integer, db.ForeignKey("users.id"))

    assignment = db.relationship("Assignment", backref=db.backref("submissions", lazy=True, cascade="all, delete-orphan"))
    
    # FIX: Explicitly add the foreign key constraint here as well
    student = db.relationship("User", foreign_keys=[student_id])
    
    grader = db.relationship("User", foreign_keys=[graded_by])



# -------------------------
# COURSE PROGRESS
# -------------------------

class CourseProgress(db.Model):
    __tablename__ = "course_progress"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete="CASCADE"))
    course_id = db.Column(db.Integer, db.ForeignKey('courses.id', ondelete="CASCADE"))
    content_type = db.Column(db.String(50))
    content_key = db.Column(db.String(100))
    completed = db.Column(db.Boolean, default=False)
    # completed_at = db.Column(db.DateTime)
    student = db.relationship("User", backref=db.backref("course_progress", lazy=True, cascade="all, delete-orphan"))
    course = db.relationship("Course", backref=db.backref("course_progress", lazy=True, cascade="all, delete-orphan"))

# live class model
class LiveClass(db.Model):
    __tablename__ = "live_classes"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"))
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)

    start_time = db.Column(db.DateTime(timezone=True), nullable=False)
    end_time = db.Column(db.DateTime(timezone=True), nullable=False)

    meeting_link = db.Column(db.String(500))
    instructor_name = db.Column(db.String(100))
    status = db.Column(db.String(30), default="Scheduled") # Scheduled | Live | Completed | Cancelled

    message = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    course = db.relationship("Course", backref=db.backref("live_classes", lazy=True, cascade="all, delete-orphan"))

# subscribe models
class Subscriber(db.Model):
    __tablename__ = "subscribers"

    id = db.Column(db.Integer, primary_key=True)

    email = db.Column(db.String(255), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=True)
    message = db.Column(db.String(1000), nullable=True)

    subscribed_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )
    
# certificates table
class Certificate(db.Model):
    __tablename__ = "certificates"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"))
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"))
    course_code = db.Column(db.String(20), nullable=False)
    duration_months = db.Column(db.Integer, nullable=True)
    completion_date = db.Column(db.Date, nullable=True)
    grade = db.Column(db.String(10), nullable=True)
    project_title = db.Column(db.String(200), nullable=True)
    description = db.Column(db.Text, nullable=True)
    instructor_name = db.Column(db.String(100), nullable=True)
    certificate_number = db.Column(db.String(50), unique=True, nullable=False)
    

    verification_token = db.Column(db.String(100), unique=True, nullable=False)
    status = db.Column(db.String(20), default="verified")  # verified | revoked | expired

    issued_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    student = db.relationship("User", backref=db.backref("certificates", lazy=True, cascade="all, delete-orphan"))
    course = db.relationship("Course", backref=db.backref("certificates", lazy=True, cascade="all, delete-orphan"))


class Credential(db.Model):
    """Publicly verifiable non-course credentials issued by an administrator."""
    __tablename__ = "credentials"

    id = db.Column(db.Integer, primary_key=True)
    credential_type = db.Column(db.String(30), nullable=False, default="certificate")
    credential_number = db.Column(db.String(60), unique=True, nullable=False)
    verification_token = db.Column(db.String(100), unique=True, nullable=False)

    holder_name = db.Column(db.String(150), nullable=False)
    holder_email = db.Column(db.String(150))
    title = db.Column(db.String(200), nullable=False)
    organization = db.Column(db.String(200), nullable=False, default="Educational Society")
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    issue_date = db.Column(db.Date, nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default="verified")
    extra_details = db.Column(db.JSON)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )
    
    
class StudentActivity(db.Model):
    __tablename__ = "student_activities"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    last_login = db.Column(db.DateTime(timezone=True))
    last_logout = db.Column(db.DateTime(timezone=True))
    login_count = db.Column(db.Integer, default=0)
    last_seen_at = db.Column(db.DateTime(timezone=True)) ## if not logged out properly, this will be used to track the last activity time
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    session_duration = db.Column(db.Interval, nullable=True)  # Duration of the session

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    student = db.relationship("User", backref=db.backref("activities", lazy=True, cascade="all, delete-orphan"))


# -------------------------
# CODING BOOTCAMPS
# -------------------------

class Bootcamp(db.Model):
    __tablename__ = "bootcamps"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(200), unique=True, nullable=False, index=True)
    description = db.Column(db.Text)
    curriculum = db.Column(db.JSON, default=list)
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    registration_start_date = db.Column(db.DateTime(timezone=True))
    registration_end_date = db.Column(db.DateTime(timezone=True))
    meeting_link = db.Column(db.String(500))
    whatsapp_group_link = db.Column(db.String(500))
    max_participants = db.Column(db.Integer)
    certificate_enabled = db.Column(db.Boolean, default=True, nullable=False)
    registration_open = db.Column(db.Boolean, default=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    registrations = db.relationship(
        "BootcampRegistration",
        back_populates="bootcamp",
        cascade="all, delete-orphan",
        lazy=True,
    )


class BootcampRegistration(db.Model):
    __tablename__ = "bootcamp_registrations"
    __table_args__ = (
        db.UniqueConstraint("bootcamp_id", "email", name="uq_bootcamp_registration_email"),
        db.UniqueConstraint("bootcamp_id", "phone", name="uq_bootcamp_registration_phone"),
        db.Index("ix_bootcamp_registration_status", "bootcamp_id", "registration_status"),
        db.Index("ix_bootcamp_registration_created", "bootcamp_id", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    bootcamp_id = db.Column(db.Integer, db.ForeignKey("bootcamps.id", ondelete="CASCADE"), nullable=False)
    registration_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(255), nullable=False, index=True)
    phone = db.Column(db.String(20), nullable=False, index=True)
    age_group = db.Column(db.String(50), nullable=False)
    city = db.Column(db.String(100))
    state = db.Column(db.String(100))
    education_level = db.Column(db.String(100), nullable=False)
    institution_name = db.Column(db.String(200))
    course = db.Column(db.String(150))
    year_of_study = db.Column(db.String(50))
    coding_experience = db.Column(db.String(50))
    interested_area = db.Column(db.String(100))
    motivation = db.Column(db.Text)
    referral_source = db.Column(db.String(100))
    referral_code = db.Column(db.String(100))
    terms_accepted = db.Column(db.Boolean, default=False, nullable=False)
    marketing_consent = db.Column(db.Boolean, default=False, nullable=False)
    utm_source = db.Column(db.String(100))
    utm_medium = db.Column(db.String(100))
    utm_campaign = db.Column(db.String(100))
    utm_content = db.Column(db.String(100))
    registration_status = db.Column(db.String(30), default="confirmed", nullable=False)
    attendance_status = db.Column(db.String(30), default="not_attended", nullable=False)
    email_sent = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    bootcamp = db.relationship("Bootcamp", back_populates="registrations")


class ChatConversation(db.Model):
    __tablename__ = "chat_conversations"
    __table_args__ = (
        db.Index("ix_chat_conversation_user_activity", "user_id", "updated_at"),
        db.Index("ix_chat_conversation_guest_activity", "guest_subject_hash", "updated_at"),
    )

    id = db.Column(db.String(36), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"))
    guest_subject_hash = db.Column(db.String(64))
    title = db.Column(db.String(160), nullable=False)
    language = db.Column(db.String(20), nullable=False, default="english")
    pending_action = db.Column(db.JSON)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    messages = db.relationship(
        "ChatMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ChatMessage.created_at",
    )


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"
    __table_args__ = (
        db.CheckConstraint("role IN ('user', 'assistant')", name="ck_chat_message_role"),
        db.Index("ix_chat_message_conversation_created", "conversation_id", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(
        db.String(36),
        db.ForeignKey("chat_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role = db.Column(db.String(16), nullable=False)
    content = db.Column(db.Text, nullable=False)
    sources = db.Column(db.JSON)
    intent = db.Column(db.String(50))
    provider_status = db.Column(db.String(50))
    model_name = db.Column(db.String(100))
    prompt_tokens = db.Column(db.Integer)
    completion_tokens = db.Column(db.Integer)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    conversation = db.relationship("ChatConversation", back_populates="messages")
    feedback = db.relationship(
        "ChatbotFeedback",
        back_populates="message",
        uselist=False,
        cascade="all, delete-orphan",
    )


class ChatbotRequestUsage(db.Model):
    __tablename__ = "chatbot_request_usage"
    __table_args__ = (
        db.UniqueConstraint("subject_hash", "usage_date", name="uq_chatbot_usage_subject_date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    subject_hash = db.Column(db.String(64), nullable=False)
    usage_date = db.Column(db.Date, nullable=False)
    request_count = db.Column(db.Integer, nullable=False, default=0)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ChatbotFeedback(db.Model):
    __tablename__ = "chatbot_feedback"

    id = db.Column(db.Integer, primary_key=True)
    message_id = db.Column(
        db.Integer,
        db.ForeignKey("chat_messages.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    rating = db.Column(db.String(12), nullable=False)
    comment = db.Column(db.String(500))
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    message = db.relationship("ChatMessage", back_populates="feedback")


class ChatbotLead(db.Model):
    __tablename__ = "chatbot_leads"
    __table_args__ = (
        db.Index("ix_chatbot_lead_created", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(
        db.String(36),
        db.ForeignKey("chat_conversations.id", ondelete="SET NULL"),
    )
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(255), nullable=False, index=True)
    marketing_consent = db.Column(db.Boolean, nullable=False)
    consent_at = db.Column(db.DateTime(timezone=True), nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ChatbotKnowledgeDocument(db.Model):
    __tablename__ = "chatbot_knowledge_documents"
    __table_args__ = (
        db.Index("ix_chatbot_knowledge_active_updated", "is_active", "updated_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(80), nullable=False, default="general")
    source_url = db.Column(db.String(500))
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    is_public = db.Column(db.Boolean, nullable=False, default=True)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ChatbotEvent(db.Model):
    __tablename__ = "chatbot_events"
    __table_args__ = (
        db.Index("ix_chatbot_event_type_created", "event_type", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(
        db.String(36),
        db.ForeignKey("chat_conversations.id", ondelete="SET NULL"),
    )
    event_type = db.Column(db.String(50), nullable=False)
    metadata_json = db.Column(db.JSON)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class HRDepartment(db.Model):
    __tablename__ = "hr_departments"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class EmployeeProfile(db.Model):
    __tablename__ = "employee_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    department_id = db.Column(db.Integer, db.ForeignKey("hr_departments.id"))
    employment_type = db.Column(db.String(30), nullable=False)
    designation = db.Column(db.String(120), nullable=False)
    personal_email = db.Column(db.String(255))
    phone = db.Column(db.String(30))
    joining_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    manager_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    work_mode = db.Column(db.String(30), nullable=False, default="remote")
    working_hours = db.Column(db.Numeric(4, 2), nullable=False, default=8)
    monthly_compensation = db.Column(db.Numeric(12, 2))
    payment_cycle = db.Column(db.String(30))
    address = db.Column(db.Text)
    emergency_contact = db.Column(db.String(100))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = db.relationship("User", foreign_keys=[user_id], backref=db.backref("employee_profile", uselist=False))
    manager = db.relationship("User", foreign_keys=[manager_id])
    department = db.relationship("HRDepartment")


class EmployeeAttendance(db.Model):
    __tablename__ = "employee_attendance"
    __table_args__ = (
        db.UniqueConstraint("user_id", "attendance_date", name="uq_employee_attendance_date"),
        db.CheckConstraint(
            "check_out_at IS NULL OR check_in_at IS NULL OR check_out_at >= check_in_at",
            name="ck_employee_attendance_checkout_after_checkin",
        ),
        db.Index("ix_employee_attendance_date", "attendance_date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    attendance_date = db.Column(db.Date, nullable=False)
    check_in_at = db.Column(db.DateTime(timezone=True))
    check_out_at = db.Column(db.DateTime(timezone=True))
    total_minutes = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(30), nullable=False, default="present")
    work_mode = db.Column(db.String(30), nullable=False, default="remote")
    employee_remarks = db.Column(db.Text)
    admin_remarks = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    employee = db.relationship("User")


class AttendanceCorrection(db.Model):
    __tablename__ = "attendance_corrections"

    id = db.Column(db.Integer, primary_key=True)
    attendance_id = db.Column(db.Integer, db.ForeignKey("employee_attendance.id", ondelete="CASCADE"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    correction_type = db.Column(db.String(40), nullable=False)
    requested_check_in_at = db.Column(db.DateTime(timezone=True))
    requested_check_out_at = db.Column(db.DateTime(timezone=True))
    reason = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    admin_remarks = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    reviewed_at = db.Column(db.DateTime(timezone=True))

    employee = db.relationship("User", foreign_keys=[user_id])
    reviewer = db.relationship("User", foreign_keys=[reviewed_by])
    attendance = db.relationship("EmployeeAttendance")


class LeaveType(db.Model):
    __tablename__ = "leave_types"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class EmployeeLeaveBalance(db.Model):
    __tablename__ = "employee_leave_balances"
    __table_args__ = (
        db.UniqueConstraint("user_id", "leave_type_id", name="uq_employee_leave_balance_type"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    leave_type_id = db.Column(db.Integer, db.ForeignKey("leave_types.id"), nullable=False)
    entitled_days = db.Column(db.Numeric(6, 2), nullable=False, default=0)
    used_days = db.Column(db.Numeric(6, 2), nullable=False, default=0)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    employee = db.relationship("User")
    leave_type = db.relationship("LeaveType")


class EmployeeLeaveRequest(db.Model):
    __tablename__ = "employee_leave_requests"
    __table_args__ = (
        db.Index("ix_employee_leave_status", "status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    leave_type_id = db.Column(db.Integer, db.ForeignKey("leave_types.id"), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    half_day = db.Column(db.Boolean, nullable=False, default=False)
    requested_days = db.Column(db.Numeric(6, 2), nullable=False)
    reason = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")
    admin_remarks = db.Column(db.Text)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    reviewed_at = db.Column(db.DateTime(timezone=True))

    employee = db.relationship("User", foreign_keys=[user_id])
    reviewer = db.relationship("User", foreign_keys=[reviewed_by])
    leave_type = db.relationship("LeaveType")


class EmployeeTicket(db.Model):
    __tablename__ = "employee_tickets"
    __table_args__ = (
        db.Index("ix_employee_ticket_status", "status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    ticket_ref = db.Column(db.String(32), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(60), nullable=False)
    priority = db.Column(db.String(20), nullable=False, default="medium")
    status = db.Column(db.String(30), nullable=False, default="open")
    sensitive = db.Column(db.Boolean, nullable=False, default=False)
    assigned_to = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    employee = db.relationship("User", foreign_keys=[user_id])
    assignee = db.relationship("User", foreign_keys=[assigned_to])


class EmployeeTicketMessage(db.Model):
    __tablename__ = "employee_ticket_messages"

    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("employee_tickets.id", ondelete="CASCADE"), nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    author = db.relationship("User")
    ticket = db.relationship("EmployeeTicket", backref=db.backref("messages", lazy="select", cascade="all, delete-orphan"))


class EmployeeNotification(db.Model):
    __tablename__ = "employee_notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(40), nullable=False, default="account")
    action_url = db.Column(db.String(255))
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    employee = db.relationship("User", backref=db.backref("employee_notifications", lazy=True, cascade="all, delete-orphan"))


class CompanyHoliday(db.Model):
    __tablename__ = "company_holidays"

    id = db.Column(db.Integer, primary_key=True)
    holiday_date = db.Column(db.Date, unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class HRAnnouncement(db.Model):
    __tablename__ = "hr_announcements"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    published_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    author = db.relationship("User")


class EmployeeActivationToken(db.Model):
    __tablename__ = "employee_activation_tokens"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = db.Column(db.String(64), unique=True, nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    used_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    employee = db.relationship("User")


class EmployeeLoginThrottle(db.Model):
    __tablename__ = "employee_login_throttles"

    identifier_hash = db.Column(db.String(64), primary_key=True)
    failed_attempts = db.Column(db.Integer, nullable=False, default=0)
    window_started_at = db.Column(db.DateTime(timezone=True), nullable=False)
    blocked_until = db.Column(db.DateTime(timezone=True))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class RevokedAccessToken(db.Model):
    __tablename__ = "revoked_access_tokens"

    jti = db.Column(db.String(64), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    revoked_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class HRAuditLog(db.Model):
    __tablename__ = "hr_audit_logs"
    __table_args__ = (
        db.Index("ix_hr_audit_created_at", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    actor_role = db.Column(db.String(40))
    action = db.Column(db.String(80), nullable=False)
    target_type = db.Column(db.String(60), nullable=False)
    target_id = db.Column(db.String(64))
    changes_json = db.Column(db.JSON)
    request_id = db.Column(db.String(64))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    actor = db.relationship("User")