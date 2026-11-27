from datetime import datetime, timezone

from models import BootcampRegistration, db


def registration_counts_for(bootcamp_ids):
    if not bootcamp_ids:
        return {}
    rows = (
        db.session.query(
            BootcampRegistration.bootcamp_id,
            db.func.count(BootcampRegistration.id),
        )
        .filter(BootcampRegistration.bootcamp_id.in_(bootcamp_ids))
        .group_by(BootcampRegistration.bootcamp_id)
        .all()
    )
    return dict(rows)


def registration_closure_reason(
    bootcamp,
    now=None,
    registration_count=None,
    check_capacity=True,
):
    if not bootcamp.registration_open:
        return "closed"

    now = now or datetime.now(timezone.utc)
    if bootcamp.registration_start_date:
        start = bootcamp.registration_start_date
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if now < start:
            return "not_yet_open"

    if bootcamp.registration_end_date:
        end = bootcamp.registration_end_date
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        if now > end:
            return "deadline_passed"

    if check_capacity and bootcamp.max_participants:
        if registration_count is None:
            registration_count = BootcampRegistration.query.filter_by(
                bootcamp_id=bootcamp.id
            ).count()
        if registration_count >= bootcamp.max_participants:
            return "capacity_reached"

    return None
