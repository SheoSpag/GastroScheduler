"""
One line per request and per event. In production it is JSON, which any log tool reads. It never has the
address or the email of anyone, the body, the query or the ids inside the path: only which route it was.
"""
import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

request_id = ContextVar("request_id", default=None)


class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname, "logger": record.name, "message": record.getMessage(),
        }
        if request_id.get():
            entry["request_id"] = request_id.get()
        entry |= getattr(record, "fields", {})
        if record.exc_info:
            entry["error"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def configure(as_json: bool):
    if not as_json:
        logging.getLogger("app").setLevel(logging.INFO)
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers, root.level = [handler], logging.INFO
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # It has the address of every visitor. Our own line replaces it.
    logging.getLogger("uvicorn.access").disabled = True
