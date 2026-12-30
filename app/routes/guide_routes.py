from fastapi import APIRouter

from app.auth.sessions import DB, CurrentOwner
from app.crud import guide as guides
from app.schemas.common import PathId
from app.schemas.guide import GuideApply, GuideOut, GuidePreview, GuidePreviewRequest, GuideUpdate
from services import assistant

router = APIRouter()

def with_assistant(guide: dict, db, owner, branch_id: int):
    return {**guide, "assistant": assistant.status_for(db, owner, branch_id)}

@router.get("", response_model=GuideOut)
def get_guide(branch_id: PathId, owner: CurrentOwner, db: DB):
    return with_assistant(guides.read_guide(db, owner, branch_id), db, owner, branch_id)

@router.put("", response_model=GuideOut)
def save_guide(branch_id: PathId, data: GuideUpdate, owner: CurrentOwner, db: DB):
    """Keeps the answers, to go on later. It configures nothing."""
    return with_assistant(guides.save_draft(db, owner, branch_id, data), db, owner, branch_id)

@router.post("/preview", response_model=GuidePreview)
def preview_guide(branch_id: PathId, data: GuidePreviewRequest, owner: CurrentOwner, db: DB):
    """What is missing and how many people each hour would need. It does not save anything."""
    return guides.preview(db, owner, branch_id, data.draft, data.complete)

@router.post("/apply", response_model=GuideOut)
def apply_guide(branch_id: PathId, data: GuideApply, owner: CurrentOwner, db: DB):
    """Sets up the branch with what the owner has confirmed: all of it or nothing."""
    return with_assistant(guides.apply(db, owner, branch_id, data.version, data.draft), db, owner, branch_id)
