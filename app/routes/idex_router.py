from fastapi import APIRouter, Depends

from app.auth.sessions import check_can_write, get_account, get_employee_account, get_session_account
from app.routes.auth_routes import public_router as public_auth_router, router as auth_router
from app.routes.company_routes import router as company_router
from app.routes.branch_routes import router as branch_router
from app.routes.guide_routes import router as guide_router
from app.routes.day_settings_routes import router as day_settings_router
from app.routes.employee_routes import router as employee_router
from app.routes.lock_routes import router as lock_router
from app.routes.area_routes import router as area_router
from app.routes.role_routes import router as role_router
from app.routes.shift_routes import router as shift_router
from app.routes.schedule_routes import router as schedule_router, version_router
from app.routes.request_routes import branch_router as branch_request_router, router as request_router
from app.routes.announcement_routes import branch_router as branch_announcement_router, router as announcement_router
from app.routes.audit_routes import router as audit_router
from app.routes.cover_routes import router as cover_router
from app.routes.time_routes import router as time_router
from app.routes.portal_routes import router as portal_router
from app.routes.manager_routes import router as manager_router

router = APIRouter()

router.include_router(public_auth_router, prefix="/auth", tags=["auth"])
router.include_router(auth_router, prefix="/auth", tags=["auth"], dependencies=[Depends(get_session_account)])

# Employees only have these, and only employees have them.
router.include_router(portal_router, prefix="/me", tags=["portal"], dependencies=[Depends(get_employee_account), Depends(check_can_write)])

# Everything else needs the account of someone who plans, even if a route forgets to ask for it.
private = APIRouter(dependencies=[Depends(get_account), Depends(check_can_write)])
private.include_router(manager_router, prefix="/manager", tags=["managers"])
private.include_router(company_router, prefix="/company", tags=["companies"])
private.include_router(branch_router, prefix="/branch", tags=["branches"])
private.include_router(day_settings_router, prefix="/branch/{branch_id}/settings", tags=["day_settings"])
private.include_router(guide_router, prefix="/branch/{branch_id}/guide", tags=["guide"])
private.include_router(schedule_router, prefix="/branch/{branch_id}/schedule", tags=["schedule"])
private.include_router(version_router, prefix="/version", tags=["schedule"])
private.include_router(branch_request_router, prefix="/branch/{branch_id}", tags=["requests"])
private.include_router(request_router, prefix="/request", tags=["requests"])
private.include_router(branch_announcement_router, prefix="/branch/{branch_id}", tags=["announcements"])
private.include_router(announcement_router, prefix="/announcement", tags=["announcements"])
private.include_router(audit_router, prefix="/audit", tags=["audit"])
private.include_router(employee_router, prefix="/employee", tags=["employees"])
private.include_router(lock_router, prefix="/lock", tags=["locks"])
private.include_router(area_router, prefix="/area", tags=["areas"])
private.include_router(role_router, prefix="/role", tags=["roles"])
private.include_router(shift_router, prefix="/shift", tags=["shifts"])
private.include_router(cover_router, prefix="/cover", tags=["covers"])
private.include_router(time_router, prefix="/time", tags=["time clock"])
router.include_router(private)
