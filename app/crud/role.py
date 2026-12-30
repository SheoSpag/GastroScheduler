from fastapi import status
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, lock_row, visible
from app.crud.audit import record
from app.crud.limits import MAX_AREAS, MAX_ROLES, check_room
from app.exceptions.customError import CustomError
from app.models import Account, Area, Employee, Role, Shift
from app.schemas.role import RoleCreate, RoleUpdate


def get_role(db: Session, account: Account, role_id: int):
    return get_visible(db, account, Role, role_id)

def get_roles(db: Session, account: Account, skip: int, limit: int):
    return visible(db, account, Role).order_by(Role.id).offset(skip).limit(limit).all()

def get_role_employees(db: Session, account: Account, role_id: int, skip: int, limit: int):
    get_role(db, account, role_id)
    return visible(db, account, Employee).filter(Employee.roles.any(Role.id == role_id)).order_by(Employee.id).offset(skip).limit(limit).all()

def _area_for(db: Session, account: Account, area: Area, is_management: bool, own_area: str | None, role_id: int | None = None):
    """
    Where a role can be. The minimum is of the area, and that of management may give way: so all its roles are of
    management or none is. Otherwise it needs another area, which opens at the same hours.
    """
    if all(role.is_management == is_management for role in area.roles if role.id != role_id):
        return area
    if not own_area:
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="Management needs an area of its own")
    check_room(db, Area, Area.branch_id == area.branch_id, MAX_AREAS)
    new_area = Area(name=own_area, opening_time=area.opening_time, closing_time=area.closing_time, minimum_staff=1, maximum_staff=3, branch_id=area.branch_id)
    db.add(new_area)
    db.flush()
    record(db, account, "area.created", new_area.id, branch_id=area.branch_id)
    return new_area

def new_role(db: Session, account: Account, role: RoleCreate):
    """Without its commit, for whoever creates it together with other things."""
    area = get_visible(db, account, Area, role.area_id)
    lock_row(db, area)
    check_room(db, Role, Role.area_id == role.area_id, MAX_ROLES)

    area = _area_for(db, account, area, role.is_management, role.own_area)
    created_role = Role(name=role.name, area_id=area.id, is_management=role.is_management)
    db.add(created_role)
    db.flush()
    record(db, account, "role.created", created_role.id, area_id=area.id)
    return created_role

def create_role(db: Session, account: Account, role: RoleCreate):
    created_role = new_role(db, account, role)
    db.commit()
    return created_role

def update_role(db: Session, account: Account, role_id: int, role: RoleUpdate):
    searched_role = get_role(db, account, role_id)
    fields = []
    if role.name is not None:
        searched_role.name = role.name
        fields.append("name")
    if role.is_management is not None and role.is_management != searched_role.is_management:
        lock_branch(db, searched_role.area.branch_id)
        lock_row(db, searched_role.area)
        area = _area_for(db, account, searched_role.area, role.is_management, role.own_area, role_id)
        fields += ["is_management"] if area.id == searched_role.area_id else ["area_id", "is_management"]
        searched_role.area = area
        searched_role.is_management = role.is_management
    if fields:
        record(db, account, "role.updated", role_id, fields=sorted(fields))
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
