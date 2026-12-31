"""What is kept about a person or a company, as plain data (GDPR, articles 15 and 20)."""
from sqlalchemy.orm import Session, selectinload

from app.crud.audit import record
from app.crud.missed import still_missed
from app.models import (
    Account, Announcement, Area, AuditEntry, Branch, Company, CoverAnswer, CoverRequest, DaySettings, Employee, Lock, Notification, PublishedShift, PushSubscription, Role, ScheduleVersion,
    SetupGuide, Shift, TimeEntry, TimeOffRequest,
)

SECRET = {"hashed_password", "token_version", "endpoint", "public_key", "secret"}  # with those of a telephone, somebody could write to it
# What the portal does not show to the person: what they earn, and what somebody else wrote that they prefer.
INTERNAL = ("pay_type", "hourly_wage", "monthly_salary", "preferred_role_id", "preferred_days", "preferred_band", "management_mode")


def _row(row, *without):
    return {column.key: getattr(row, column.key) for column in row.__table__.columns if column.key not in SECRET and column.key not in without}

def _rows(query, *without):
    return [_row(row, *without) for row in query]

def _time(query, *without):
    return [{**_row(entry, *without), "breaks": _rows(entry.breaks, "id", "entry_id")} for entry in query.options(selectinload(TimeEntry.breaks)).order_by(TimeEntry.id)]

def _cover(request: CoverRequest):
    return {"date": request.date, "start": request.start_date_time, "end": request.end_date_time, "area": request.area_name}

def _absences(db: Session, query, *hidden):
    """With the hours that they did not work, as they are seen on every screen."""
    locks = query.all()
    left = still_missed(db, locks)
    return [{**_row(lock, *hidden), "missed_minutes": left.get(lock.id)} for lock in locks]

def export_employee(db: Session, account: Account, employee: Employee, by_themselves: bool = False):
    """
    If they download it themselves, without what the company has not told them yet (drafts and the notes of managers)
    nor their pay and preferences, which the portal never shows. The copy says so, and the manager can give them the complete one.
    """
    who, account = account, employee.account
    published = db.query(PublishedShift).join(ScheduleVersion).filter(ScheduleVersion.is_current, PublishedShift.employee_id == employee.id)
    data = {
        "employee": _row(employee, *(INTERNAL if by_themselves else [])),
        "roles": [{"role": role.name, "area": role.area.name} for role in employee.roles],
        "account": _row(account) if account else None,
        "published_shifts": _rows(published.order_by(PublishedShift.date), "role_id"),
        "absences": _absences(db, db.query(Lock).filter(Lock.employee_id == employee.id).order_by(Lock.locked_date), *(["note", "reason_before"] if by_themselves else [])),
        "requests": _rows(db.query(TimeOffRequest).filter(TimeOffRequest.employee_id == employee.id).order_by(TimeOffRequest.id)),
        "notifications": _rows(db.query(Notification).filter(Notification.account_id == account.id).order_by(Notification.id)) if account else [],
    }
    data["worked_time"] = _time(db.query(TimeEntry).filter(TimeEntry.employee_id == employee.id), *(["note", "approved_by_id"] if by_themselves else []))
    data["cover_answers"] = [
        {**_row(answer), **_cover(request)}
        for answer, request in db.query(CoverAnswer, CoverRequest).join(CoverAnswer.request).filter(CoverAnswer.employee_id == employee.id).order_by(CoverAnswer.id)
    ]
    data["shifts_not_worked"] = [{**_cover(request), "status": request.status} for request in db.query(CoverRequest).filter(CoverRequest.absent_id == employee.id).order_by(CoverRequest.id)]
    data["shifts_covered"] = [_cover(request) for request in db.query(CoverRequest).filter(CoverRequest.covered_by_id == employee.id).order_by(CoverRequest.id)]
    data["devices_with_notices"] = _rows(db.query(PushSubscription).filter(PushSubscription.account_id == account.id)) if account else []
    if by_themselves:
        data["not_included"] = "Pay, preferences, drafts and internal notes. The company can give you the complete copy."
    else:
        data["bonuses"] = _rows(employee.bonuses)
        data["shifts"] = _rows(db.query(Shift).filter(Shift.employee_id == employee.id).order_by(Shift.date))
    record(db, who, "employee.exported", employee.id)
    db.commit()
    return data

def export_company(db: Session, account: Account):
    company_id = account.company_id
    branches = db.query(Branch.id).filter(Branch.company_id == company_id)
    areas = db.query(Area.id).filter(Area.branch_id.in_(branches))
    employees = db.query(Employee.id).filter(Employee.branch_id.in_(branches))
    versions = db.query(ScheduleVersion.id).filter(ScheduleVersion.branch_id.in_(branches))
    company_areas = db.query(Area).filter(Area.id.in_(areas)).order_by(Area.id).all()
    data = {
        "company": _row(db.get(Company, company_id)),
        "accounts": _rows(db.query(Account).filter(Account.company_id == company_id).order_by(Account.id)),
        "branches": _rows(db.query(Branch).filter(Branch.company_id == company_id).order_by(Branch.id)),
        "day_settings": _rows(db.query(DaySettings).filter(DaySettings.branch_id.in_(branches))),
        "areas": [{**_row(area), "peaks": _rows(area.peaks)} for area in company_areas],
        "roles": _rows(db.query(Role).filter(Role.area_id.in_(areas)).order_by(Role.id)),
        "employees": [{**_row(employee), "role_ids": employee.role_ids, "bonuses": _rows(employee.bonuses)} for employee in db.query(Employee).filter(Employee.id.in_(employees)).order_by(Employee.id)],
        "absences": _absences(db, db.query(Lock).filter(Lock.employee_id.in_(employees)).order_by(Lock.id)),
        "requests": _rows(db.query(TimeOffRequest).filter(TimeOffRequest.employee_id.in_(employees)).order_by(TimeOffRequest.id)),
        "shifts": _rows(db.query(Shift).filter(Shift.employee_id.in_(employees)).order_by(Shift.id)),
        "schedule_versions": _rows(db.query(ScheduleVersion).filter(ScheduleVersion.id.in_(versions)).order_by(ScheduleVersion.id)),
        "published_shifts": _rows(db.query(PublishedShift).filter(PublishedShift.version_id.in_(versions)).order_by(PublishedShift.id)),
        "worked_time": _time(db.query(TimeEntry).filter(TimeEntry.branch_id.in_(branches))),
        "cover_requests": [
            {**_row(request), "answers": _rows(request.answers, "id", "request_id")}
            for request in db.query(CoverRequest).filter(CoverRequest.branch_id.in_(branches)).options(selectinload(CoverRequest.answers)).order_by(CoverRequest.id)
        ],
        "announcements": _rows(db.query(Announcement).filter(Announcement.branch_id.in_(branches)).order_by(Announcement.id)),
        "setup_guides": _rows(db.query(SetupGuide).filter(SetupGuide.branch_id.in_(branches)).order_by(SetupGuide.branch_id)),
        "activity": _rows(db.query(AuditEntry).filter(AuditEntry.company_id == company_id).order_by(AuditEntry.id)),
    }
    if account.id:  # the console of the server records it in its own way
        record(db, account, "company.exported", company_id)
        db.commit()
    return data
