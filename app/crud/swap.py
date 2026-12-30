"""Two people exchange their shifts. Each shift keeps its day, its hours and its role: only who works it changes."""
from fastapi import status
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, lock_row
from app.crud.audit import record
from app.crud.employee import add_role, take_role_away
from app.crud.shift import check_version, in_audit, validate_shift
from app.exceptions.customError import CustomError
from app.models import Account, Role, Shift
from app.schemas.shift import SwapIn


def _refuse(detail: str, employee=None, **data):
    raise CustomError(status_code=status.HTTP_409_CONFLICT, detail={"message": detail, "employee": employee.name, "employee_id": employee.id, **data} if employee else detail)

def swap_shifts(db: Session, account: Account, shift_id: int, swap: SwapIn):
    """
    Both or none, with the rules checked on how the two end up. A role that somebody lacks is added only if the
    request says so. Returns the two shifts and the roles that were added, which is what undoing it needs.
    """
    first, second = get_visible(db, account, Shift, shift_id), get_visible(db, account, Shift, swap.other_id)
    # Always in the same order, so that two swaps at once never wait for each other.
    for branch_id in sorted({first.role.area.branch_id, second.role.area.branch_id}):
        lock_branch(db, branch_id)
    for shift in sorted({first, second}, key=lambda shift: shift.id):
        lock_row(db, shift)
    check_version(first, swap.version)
    check_version(second, swap.other_version)
    one, other = first.employee, second.employee
    if one.id == other.id:
        _refuse("Both shifts are of the same person")
    for employee in sorted((one, other), key=lambda employee: employee.id):
        get_visible(db, account, type(employee), employee.id)  # they may be of another branch by now
        lock_row(db, employee)

    before = {shift.id: in_audit(shift) for shift in (first, second)}
    accepted = {(item.employee_id, item.role_id) for item in swap.add_roles}
    added = []
    for employee, shift in ((other, first), (one, second)):
        if shift.role in employee.roles:
            continue
        if (employee.id, shift.role_id) not in accepted:
            _refuse("The employee does not have the role assigned", employee, role_id=shift.role_id)
        add_role(db, account, employee, shift.role)
        added.append({"employee_id": employee.id, "role_id": shift.role_id})
    for employee, shift in ((other, first), (one, second)):
        try:
            validate_shift(db, account, employee, shift.role, shift.start_date_time, shift.end_date_time, ignored={first.id, second.id})
        except CustomError as problem:
            raise CustomError(problem.status_code, {"message": problem.detail, "employee": employee.name, "employee_id": employee.id}) from None

    first.employee, second.employee = other, one
    first.is_pinned, second.is_pinned = swap.is_pinned, swap.other_is_pinned
    for shift in (first, second):
        shift.version += 1
    db.flush()
    for item in swap.remove_roles:
        employee = next((person for person in (one, other) if person.id == item.employee_id), None)
        role = get_visible(db, account, Role, item.role_id)
        if employee and role in employee.roles:
            take_role_away(db, account, employee, role)
    for shift, with_shift in ((first, second), (second, first)):
        record(db, account, "shift.swapped", shift.id, with_shift=with_shift.id, before=before[shift.id], after=in_audit(shift))
    db.commit()
    return {"shift": first, "other": second, "added_roles": added}
