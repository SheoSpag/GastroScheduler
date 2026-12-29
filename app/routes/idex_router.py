from fastapi import APIRouter, Depends

from app.auth.sessions import get_account, get_session_account
from app.routes.auth_routes import public_router as public_auth_router, router as auth_router
from app.routes.company_routes import router as company_router
from app.routes.branch_routes import router as branch_router
from app.routes.day_settings_routes import router as day_settings_router
from app.routes.employee_routes import router as employee_router
from app.routes.lock_routes import router as lock_router
from app.routes.area_routes import router as area_router
from app.routes.role_routes import router as role_router
from app.routes.shift_routes import router as shift_router
from app.routes.schedule_routes import router as schedule_router
from app.routes.manager_routes import router as manager_router

router = APIRouter()

router.include_router(public_auth_router, prefix="/auth", tags=["auth"])
router.include_router(auth_router, prefix="/auth", tags=["auth"], dependencies=[Depends(get_session_account)])

# Everything else needs an account, even if a route forgets to ask for it.
private = APIRouter(dependencies=[Depends(get_account)])
private.include_router(manager_router, prefix="/manager", tags=["managers"])
private.include_router(company_router, prefix="/company", tags=["companies"])
private.include_router(branch_router, prefix="/branch", tags=["branches"])
private.include_router(day_settings_router, prefix="/branch/{branch_id}/settings", tags=["day_settings"])
private.include_router(schedule_router, prefix="/branch/{branch_id}/schedule", tags=["schedule"])
private.include_router(employee_router, prefix="/employee", tags=["employees"])
private.include_router(lock_router, prefix="/lock", tags=["locks"])
private.include_router(area_router, prefix="/area", tags=["areas"])
private.include_router(role_router, prefix="/role", tags=["roles"])
private.include_router(shift_router, prefix="/shift", tags=["shifts"])
router.include_router(private)
