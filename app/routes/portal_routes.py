"""What employees use. No route takes the id of an employee, a branch or a company: it is always their own."""
from datetime import date
from typing import Annotated, List

from fastapi import APIRouter, Query, Request, status

from app.auth.rate_limit import client_address
from app.auth.sessions import DB, CurrentEmployee
from app.crud import announcement as announcements, clock, cover, notification as notifications, portal, request as requests
from app.crud.export import export_employee
from app.schemas.account import Me
from app.schemas.announcement import AnnouncementOut
from app.schemas.clock import OwnClock, OwnTimeEntry, Position
from app.schemas.common import Limit, PathId, Skip
from app.schemas.cover import CoverReply, OwnCover
from app.schemas.portal import NotificationOut, OwnAbsence, OwnShift, PreferencesUpdate, PublishedWeek
from app.schemas.request import RequestCreate, RequestOut

router = APIRouter()

From, To = Annotated[date, Query(alias="from")], Annotated[date, Query(alias="to")]

@router.get("/shifts", response_model=List[OwnShift])
def get_own_shifts(first: From, last: To, account: CurrentEmployee, db: DB):
    return portal.get_own_shifts(db, account, first, last)

@router.get("/weeks", response_model=List[PublishedWeek])
def get_published_weeks(first: From, last: To, account: CurrentEmployee, db: DB):
    return portal.get_published_weeks(db, account, first, last)

@router.get("/absences", response_model=List[OwnAbsence])
def get_own_absences(first: From, last: To, account: CurrentEmployee, db: DB):
    return portal.get_own_absences(db, account, first, last)

@router.get("/requests", response_model=List[RequestOut])
def get_own_requests(account: CurrentEmployee, db: DB, skip: Skip = 0, limit: Limit = 100):
    return requests.get_own_requests(db, account, skip, limit)

@router.post("/requests", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
def create_request(data: RequestCreate, account: CurrentEmployee, db: DB):
    return requests.create_request(db, account, data)

@router.post("/requests/{request_id}/cancel", response_model=RequestOut)
def cancel_request(request_id: PathId, account: CurrentEmployee, db: DB):
    return requests.cancel_request(db, account, request_id)

@router.get("/clock", response_model=OwnClock)
def get_own_clock(account: CurrentEmployee, db: DB):
    """Whether they are working now, and the shift that they could start."""
    return clock.get_own_clock(db, account)

@router.post("/clock/start", response_model=OwnClock)
def start_work(position: Position, request: Request, account: CurrentEmployee, db: DB):
    return clock.start_work(db, account, position, client_address(request))

@router.post("/clock/break", response_model=OwnClock)
def start_break(account: CurrentEmployee, db: DB):
    return clock.start_break(db, account)

@router.post("/clock/resume", response_model=OwnClock)
def end_break(account: CurrentEmployee, db: DB):
    return clock.end_break(db, account)

@router.post("/clock/end", response_model=OwnClock)
def end_work(position: Position, request: Request, account: CurrentEmployee, db: DB):
    return clock.end_work(db, account, position, client_address(request))

@router.get("/time", response_model=List[OwnTimeEntry])
def get_own_time(first: From, last: To, account: CurrentEmployee, db: DB):
    return clock.get_own_time(db, account, first, last)

@router.get("/covers", response_model=List[OwnCover])
def get_own_covers(account: CurrentEmployee, db: DB):
    """The shifts that somebody asked them to cover."""
    return cover.get_own_covers(db, account)

@router.post("/covers/{cover_id}/answer", response_model=OwnCover)
def answer_cover(cover_id: PathId, data: CoverReply, account: CurrentEmployee, db: DB):
    return cover.answer_cover(db, account, cover_id, data.answer)

@router.get("/announcements", response_model=List[AnnouncementOut])
def get_own_announcements(account: CurrentEmployee, db: DB):
    return announcements.get_own_announcements(db, account)

@router.get("/notifications", response_model=List[NotificationOut])
def get_notifications(account: CurrentEmployee, db: DB, skip: Skip = 0, limit: Limit = 50):
    return notifications.get_notifications(db, account, skip, limit)

@router.post("/notifications/read", status_code=status.HTTP_204_NO_CONTENT)
def read_notifications(account: CurrentEmployee, db: DB):
    notifications.read_notifications(db, account)

@router.patch("/preferences", response_model=Me)
def update_preferences(data: PreferencesUpdate, account: CurrentEmployee, db: DB):
    return portal.update_preferences(db, account, data)

@router.get("/export")
def export_own_data(account: CurrentEmployee, db: DB):
    return export_employee(db, account, account.employee, by_themselves=True)
