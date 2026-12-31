"""What waits for a manager, all in one answer: every screen asks for it."""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.auth.scope import visible
from app.crud.clock import count_waiting
from app.crud.cover import get_covers
from app.crud.request import get_branch_requests
from app.crud.schedule import check_monday
from app.models import Account, Branch, ScheduleVersion
from app.models.request import PENDING

MAX_REQUESTS = 100


def get_branch_news(db: Session, account: Account, branch_id: int, week_start: date):
    check_monday(week_start)
    requests = get_branch_requests(db, account, branch_id, PENDING, 0, MAX_REQUESTS)  # it checks that the account may see the branch
    weeks = visible(db, account, ScheduleVersion).filter(Branch.id == branch_id, ScheduleVersion.is_current, ScheduleVersion.week_start.in_([week_start, week_start + timedelta(days=7)]))
    return {
        "requests": requests, "published": sorted(version.week_start for version in weeks),
        "covers": get_covers(db, account, branch_id), "hours_waiting": count_waiting(db, account, branch_id),
    }
