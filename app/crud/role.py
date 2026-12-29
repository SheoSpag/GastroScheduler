from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, visible
from app.models import Account, Area, Employee, Role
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

    created_role = Role(name=role.name, area_id=role.area_id)
    db.add(created_role)
    db.commit()
    return created_role

def update_role(db: Session, account: Account, role_id: int, role: RoleUpdate):
    searched_role = get_role(db, account, role_id)
    if role.name is not None:
        searched_role.name = role.name
    db.commit()
    return searched_role

def delete_role(db: Session, account: Account, role_id: int):
    searched_role = get_role(db, account, role_id)
    lock_branch(db, searched_role.area.branch_id)

    db.delete(searched_role)
    db.commit()
    return searched_role
