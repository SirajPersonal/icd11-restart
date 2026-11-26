"""A local stand-in for the OpenAI and Anthropic APIs, for tests and dry runs.

Requests to /openai go down the chat completions path, /anthropic the
messages path. A test scripts the replies with a queue of steps; when the
queue is empty, `answer(body)` decides the codes of a normal reply.
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def openai_reply(obj: dict, prompt_tokens: int = 1000, cached: int = 0, completion: int = 60) -> dict:
    return {"choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": json.dumps(obj), "refusal": None}}],
            "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion,
                      "prompt_tokens_details": {"cached_tokens": cached}}}


def anthropic_reply(obj: dict, inp: int = 1000, write: int = 0, read: int = 0, out: int = 60) -> dict:
    return {"type": "message", "role": "assistant", "stop_reason": "tool_use",
            "content": [{"type": "tool_use", "id": "t1", "name": "answer", "input": obj}],
            "usage": {"input_tokens": inp, "cache_creation_input_tokens": write,
                      "cache_read_input_tokens": read, "output_tokens": out}}


def answer_obj(codes, confidence="high", search="") -> dict:
    return {"language": "en", "primary_english": "x", "qualifiers": "", "codes": list(codes),
            "search": search, "confidence": confidence}


def note_of(body: dict) -> str:
    """The note text inside a request built by coder.prompt.user_message."""
    msgs = body.get("messages") or []
    user = msgs[-1]["content"] if msgs else ""
    if "<<<" in user and ">>>" in user:
        return user.split("<<<", 1)[1].split(">>>", 1)[0].strip()
    return user


class MockAPI:
    """Steps: dict(status=, body=, headers=, delay=, raw=). Thread-safe."""

    def __init__(self, answer=None):
        self.answer = answer or (lambda body: ["BA00.Z"])
        self.steps: list[dict] = []
        self.requests: list[tuple[str, dict, dict]] = []
        self._lock = threading.Lock()
        api = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("content-length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                with api._lock:
                    api.requests.append((self.path, dict(self.headers), body))
                    step = api.steps.pop(0) if api.steps else None
                if step is None:
                    step = api.default(self.path, body)
                time.sleep(step.get("delay", 0))
                raw = step.get("raw")
                if raw is None:
                    raw = json.dumps(step.get("body", {})).encode()
                try:
                    self.send_response(step.get("status", 200))
                    for k, v in (step.get("headers") or {}).items():
                        self.send_header(k, v)
                    self.send_header("content-type", "application/json")
                    self.send_header("content-length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                except OSError:  # the client timed out and hung up
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def default(self, path: str, body: dict) -> dict:
        obj = answer_obj(self.answer(body))
        sys_text = body["system"][0]["text"] if path.startswith("/anthropic") else body["messages"][0]["content"]
        user_text = body["messages"][-1]["content"]
        st, ut = len(sys_text) // 4, len(user_text) // 4
        with self._lock:
            first = not any(p == path for p, _, _ in self.requests[:-1])
        if path.startswith("/anthropic"):
            return {"body": anthropic_reply(obj, ut, st if first else 0, 0 if first else st)}
        return {"body": openai_reply(obj, st + ut, 0 if first else st)}

    @property
    def openai_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/openai"

    @property
    def anthropic_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/anthropic"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
