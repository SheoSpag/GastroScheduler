"""The assistant of the guide."""


def status_for(db, owner, branch_id: int) -> dict:
    return {"available": False, "reason": "off", "messages_left": 0, "max_length": 0}
