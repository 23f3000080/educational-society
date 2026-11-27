from sqlalchemy.orm import joinedload

from models import (
    Bootcamp,
    Course,
    CourseProgress,
    Enrollment,
    TestSubmission,
)
from services.bootcamp_registration import (
    registration_closure_reason,
    registration_counts_for,
)
from services.chatbot.retrieval import tokenize


def _course_card(course):
    return {
        "id": course.id,
        "title": course.title,
        "course_code": course.course_code,
        "subject": course.subject,
        "class_level": course.class_level,
        "duration_months": course.duration_months,
        "fee": float(course.fee) if course.fee is not None else None,
        "currency": "INR",
        "description": course.description or "",
        "href": f"/course/{course.id}",
    }


def list_courses(query="", limit=3):
    courses = Course.query.filter_by(is_active=True).order_by(Course.title.asc()).all()
    if not courses:
        return []

    terms = set(tokenize(query))
    scored = []
    for course in courses:
        searchable = set(tokenize(
            f"{course.title or ''} {course.course_code or ''} "
            f"{course.subject or ''} {course.class_level or ''} "
            f"{course.description or ''}"
        ))
        scored.append((len(terms & searchable), course.title.lower(), course))
    scored.sort(key=lambda result: (-result[0], result[1]))
    if terms and scored[0][0] > 0:
        scored = [row for row in scored if row[0] > 0]
    return [_course_card(row[2]) for row in scored[:max(1, min(limit, 6))]]


def list_bootcamps():
    bootcamps = (
        Bootcamp.query
        .filter_by(is_active=True)
        .order_by(Bootcamp.start_date.asc(), Bootcamp.created_at.desc())
        .all()
    )
    counts = registration_counts_for([item.id for item in bootcamps])
    return [
        {
            "id": item.id,
            "title": item.title,
            "slug": item.slug,
            "description": item.description or "",
            "start_date": item.start_date.isoformat() if item.start_date else None,
            "end_date": item.end_date.isoformat() if item.end_date else None,
            "registration_open": registration_closure_reason(
                item,
                registration_count=counts.get(item.id, 0),
            ) is None,
            "href": f"/bootcamp?slug={item.slug}",
        }
        for item in bootcamps[:10]
    ]


def get_my_learning(current_user):
    if not current_user:
        raise PermissionError("authentication_required")

    enrollments = (
        Enrollment.query
        .options(joinedload(Enrollment.course))
        .filter_by(student_id=current_user.id)
        .order_by(Enrollment.enrollment_date.desc())
        .limit(10)
        .all()
    )
    progress_by_course = {}
    progress_rows = CourseProgress.query.filter_by(
        student_id=current_user.id
    ).all()
    for row in progress_rows:
        if not row.course_id:
            continue
        aggregate = progress_by_course.setdefault(
            row.course_id,
            {"completed": 0, "total": 0},
        )
        aggregate["total"] += 1
        aggregate["completed"] += int(bool(row.completed))

    summaries = []
    for enrollment in enrollments:
        course = enrollment.course
        if not course:
            continue
        progress = progress_by_course.get(
            course.id,
            {"completed": 0, "total": 0},
        )
        summaries.append({
            "course_title": course.title,
            "payment_status": enrollment.payment_status,
            "enrollment_status": enrollment.enrollment_status,
            "progress_completed_items": progress["completed"],
            "progress_tracked_items": progress["total"],
        })

    recent_test_results = (
        TestSubmission.query
        .options(joinedload(TestSubmission.test))
        .filter_by(student_id=current_user.id)
        .order_by(TestSubmission.submitted_at.desc())
        .limit(5)
        .all()
    )
    return {
        "enrollments": summaries,
        "recent_test_results": [
            {
                "test_title": result.test.title if result.test else "Test",
                "score": result.score,
                "max_score": result.max_score,
                "status": result.status,
                "submitted_at": (
                    result.submitted_at.isoformat()
                    if result.submitted_at else None
                ),
            }
            for result in recent_test_results
        ],
    }


TOOL_REGISTRY = {
    "list_courses": list_courses,
    "list_bootcamps": list_bootcamps,
    "get_my_learning": get_my_learning,
}


def execute_tool(name, current_user=None, **arguments):
    tool = TOOL_REGISTRY.get(name)
    if tool is None:
        raise ValueError("tool_not_allowed")
    if name == "get_my_learning" and not current_user:
        raise PermissionError("authentication_required")
    if name == "list_courses":
        return tool(
            query=str(arguments.get("query") or "")[:1000],
            limit=arguments.get("limit", 3),
        )
    if name == "get_my_learning":
        return tool(current_user=current_user)
    return tool()
