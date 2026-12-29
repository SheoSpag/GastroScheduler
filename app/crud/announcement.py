from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, visible
from app.crud.audit import record
from app.crud.notification import notify
from app.models import Account, Announcement, Branch, Employee
from app.schemas.announcement import AnnouncementCreate
from app.utils.clock import today


def get_announcements(db: Session, account: Account, branch_id: int, skip: int, limit: int):
    get_visible(db, account, Branch, branch_id)
    return visible(db, account, Announcement).filter(Branch.id == branch_id).order_by(Announcement.id.desc()).offset(skip).limit(limit).all()

def create_announcement(db: Session, account: Account, branch_id: int, data: AnnouncementCreate):
    get_visible(db, account, Branch, branch_id)
    announcement = Announcement(branch_id=branch_id, **data.model_dump())
    db.add(announcement)
    db.flush()
    employees = db.query(Employee.id).filter(Employee.branch_id == branch_id, Employee.is_active)
    notify(db, "announcement", {row.id: {"title": data.title} for row in employees})
    record(db, account, "announcement.created", announcement.id, branch_id=branch_id)
    db.commit()
    return announcement

def delete_announcement(db: Session, account: Account, announcement_id: int):
    announcement = get_visible(db, account, Announcement, announcement_id)
    record(db, account, "announcement.deleted", announcement_id, branch_id=announcement.branch_id)
    db.delete(announcement)
    db.commit()

def get_own_announcements(db: Session, account: Account):
    query = db.query(Announcement).filter(Announcement.branch_id == account.employee.branch_id)
    return query.filter(or_(Announcement.expires_on.is_(None), Announcement.expires_on >= today(account.company))).order_by(Announcement.id.desc()).limit(50).all()
