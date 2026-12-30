"""
A stand-in for the API of Anthropic: it answers what each step of e2e/restaurant.py prepares, and keeps what it was asked.
The server that is being tested reaches it with ANTHROPIC_BASE_URL=http://127.0.0.1:<port> and any ANTHROPIC_API_KEY.
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SAME_AREA = {"action": "set", "new_name": "", "roles": [], "minimum": -1, "maximum": -1, "opens": "", "closes": "", "suggested": []}
SAME_DAY = {"state": "same", "opens": "", "closes": "", "level": "same", "rush_change": "same", "rush": [], "suggested": []}
MANAGEMENT = {"needed": "same", "roles": [], "minimum": -1, "maximum": -1, "suggested": []}
RULES = {"change": "same", "shortest_shift_hours": -1, "longest_shift_hours": -1, "rest_hours": -1, "days_per_week": -1, "week_hours": -1, "notice_days": -1, "breaks": "same", "agreed": False}


def on(names, **values):
    return [{**SAME_DAY, "day": name, **values} for name in names.split()]

def place(name, **values):
    return {**SAME_AREA, "name": name, **values}


class Claude:
    def __init__(self, port):
        self.asked, self.next = [], []
        claude = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                claude.asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                status, body = claude.reply(claude.next.pop(0) if claude.next else 500)
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            def log_message(self, *_):
                pass

        threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever, daemon=True).start()

    def reply(self, answer):
        """A number is an error. `wait` are seconds, and `tokens` how much it says that it wrote."""
        if isinstance(answer, int):
            return answer, {"type": "error", "error": {"type": "api_error", "message": "Not now"}}
        wait, tokens = answer.pop("wait", 0), answer.pop("tokens", 200)
        time.sleep(wait)
        text = {"days": [], "areas": [], "management": MANAGEMENT, "rules": RULES, "unclear": [], "ready": False, "reply": "¿Y qué más?", **answer}
        return 200, {
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-5-6", "stop_reason": "end_turn", "stop_sequence": None,
            "content": [{"type": "text", "text": json.dumps(text)}],
            "usage": {"input_tokens": 1000, "output_tokens": tokens, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
        }
