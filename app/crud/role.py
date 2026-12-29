from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, visible
from app.crud.audit import record
from app.crud.limits import MAX_ROLES, check_room
from app.models import Account, Area, Employee, Role, Shift
from app.schemas.role import RoleCreate, RoleUpdate


def get_role(db: Session, account: Account, role_id: int):
    return get_visible(db, account, Role, role_id)

def get_roles(db: Session, account: Account, skip: int, limit: int):
    return visible(db, account, Role).order_by(Role.id).offset(skip).limit(limit).all()

def get_role_employees(db: Session, account: Account, role_id: int, skip: int, limit: int):
    get_role(db, account, role_id)
    return visible(db, account, Employee).filter(Employee.roles.any(Role.id == role_id)).order_by(Employee.id).offset(skip).limit(limit).all()

def create_role(db: Session, account: Account, role: RoleCreate):
    get_visible(db, account, Area, role.area_id)
    check_room(db, Role, Role.area_id == role.area_id, MAX_ROLES)

    created_role = Role(name=role.name, area_id=role.area_id)
    db.add(created_role)
    db.flush()
    record(db, account, "role.created", created_role.id, area_id=role.area_id)
    db.commit()
    return created_role

def update_role(db: Session, account: Account, role_id: int, role: RoleUpdate):
    searched_role = get_role(db, account, role_id)
    if role.name is not None:
        searched_role.name = role.name
        record(db, account, "role.updated", role_id, fields=["name"])
    db.commit()
    return searched_role

def delete_role(db: Session, account: Account, role_id: int):
    searched_role = get_role(db, account, role_id)
    lock_branch(db, searched_role.area.branch_id)

    lost = db.query(Shift.id).filter(Shift.role_id == role_id).count()
    db.delete(searched_role)
    record(db, account, "role.deleted", role_id, area_id=searched_role.area_id, shifts_deleted=lost)
    db.commit()
    return searched_role
