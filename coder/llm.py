"""Stdlib clients for the OpenAI and Anthropic APIs, with a hard spend cap.

Only the two fixed official hosts are called. ANTHROPIC_BASE_URL and
OPENAI_BASE_URL are ignored on purpose; tests point the clients at a local
mock through CODER_OPENAI_URL and CODER_ANTHROPIC_URL.

Every request reserves its worst-case cost (input estimated high from the
character count, output at max_tokens) in a shared ledger before it is
sent, and settles to the billed usage afterwards, so concurrent workers can
never push the total past the cap.
"""
from __future__ import annotations

import json
import os
import random
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

OPENAI_URL = "https://api.openai.com/v1/chat/completions"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
KEYS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}

# US$ per 1M tokens: (input, cache write, cache read, output). Checked on
# the provider pricing pages on 2026-11-26 (see DECISIONS.md).
PRICES = {
    "gpt-6.1-terra": (1.00, 1.00, 0.05, 5.00),
    "gpt-6-luna": (0.10, 0.125, 0.01, 0.50),
    "gpt-5.6-luna": (0.20, 0.20, 0.02, 1.20),
    "gpt-5-mini": (0.25, 0.25, 0.025, 2.00),
    "gpt-4.1-mini": (0.40, 0.40, 0.10, 1.60),
    "gpt-4o-mini": (0.15, 0.15, 0.075, 0.60),
    "claude-haiku-5-5": (0.10, 0.125, 0.01, 0.50),
    "claude-haiku-4-5": (1.00, 1.25, 0.10, 5.00),
}
UNKNOWN_PRICE = (4.00, 5.00, 4.00, 20.00)  # opus-level, cache reads at full price
# Tokens per estimated token; the Haiku 5.5 tokenizer counts about 30% more.
TOKEN_FACTOR = {"claude-haiku-5-5": 1.3}

# (model, provider, tier, extra request fields). Higher tier = more capable.
MODELS = [
    ("gpt-6.1-terra", "openai", 3, {"reasoning_effort": "none"}),
    ("claude-haiku-5-5", "anthropic", 2, {"thinking": {"type": "disabled"}}),
    ("gpt-6-luna", "openai", 2, {"reasoning_effort": "none"}),
    ("gpt-5.6-luna", "openai", 1, {"reasoning_effort": "none"}),
    ("claude-haiku-4-5", "anthropic", 1, {}),
    ("gpt-5-mini", "openai", 0, {"reasoning_effort": "minimal"}),
    ("gpt-4.1-mini", "openai", 0, {"temperature": 0}),
    ("gpt-4o-mini", "openai", 0, {"temperature": 0}),
]
PROVIDER = {m: p for m, p, _, _ in MODELS}
PARAMS = {m: x for m, _, _, x in MODELS}

MAX_OUT = 800  # max output tokens per call; the answer is about 150
TIMEOUT = 45.0  # seconds per HTTP request
RETRIES = 5  # attempts for 429 / 5xx / transport errors
EFFORTS = ["none", "minimal", "low"]
_pause = time.sleep  # tests replace this to skip backoff waits


class Failure(Exception):
    """The note keeps its offline answer."""


class _Api(Exception):
    def __init__(self, status: int, text: str, retry_after: float | None):
        super().__init__(f"HTTP {status}: {text[:200]}")
        self.status, self.text, self.retry_after = status, text, retry_after


class _Transport(Exception):
    def __init__(self, msg: str, timed_out: bool):
        super().__init__(msg)
        self.timed_out = timed_out


def provider_of(model: str) -> str:
    return PROVIDER.get(model) or ("anthropic" if model.startswith("claude") else "openai")


def est_tokens(s: str) -> int:
    """High token estimate for reservations: 3 ASCII chars or 1 other char per token."""
    n = sum(1 for ch in s if ord(ch) > 127)
    return (len(s) - n) // 3 + n + 1


def approx_tokens(s: str) -> float:
    """Typical token count for the projection: 4 ASCII chars or 1 other char per token."""
    n = sum(1 for ch in s if ord(ch) > 127)
    return (len(s) - n) / 4 + n


def price(model: str) -> tuple[float, float, float, float]:
    return PRICES.get(model, UNKNOWN_PRICE)


# ---------------------------------------------------------------- network


def proxy_for(url: str, env=os.environ) -> str | None:
    """The proxy for an https URL from HTTPS_PROXY / https_proxy, honouring NO_PROXY."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https":
        return None
    proxy = env.get("HTTPS_PROXY") or env.get("https_proxy")
    if not proxy:
        return None
    host = (u.hostname or "").lower()
    for entry in (env.get("NO_PROXY") or env.get("no_proxy") or "").split(","):
        e = entry.strip().lower().lstrip(".")
        if e == "*" or (e and (host == e or host.endswith("." + e))):
            return None
    return proxy if "://" in proxy else "http://" + proxy


def opener_for(url: str, env=os.environ) -> urllib.request.OpenerDirector:
    # An explicit handler: the no-argument ProxyHandler would read the
    # environment (and the Windows registry) and could pick up other proxies.
    proxy = proxy_for(url, env)
    return urllib.request.build_opener(urllib.request.ProxyHandler({"https": proxy} if proxy else {}))


def reachable(url: str, env=os.environ, timeout: float = 5.0) -> bool:
    """TCP connect to the proxy, or to the API host when there is no proxy."""
    target = urllib.parse.urlsplit(proxy_for(url, env) or url)
    port = target.port or (443 if target.scheme == "https" else 80)
    try:
        socket.create_connection((target.hostname, port), timeout=timeout).close()
        return True
    except OSError:
        return False


def _post(url: str, headers: dict, body: dict, timeout: float, env) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", **headers})
    try:
        with opener_for(url, env).open(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        try:
            text = e.read().decode("utf-8", "replace")
        except Exception:
            text = ""
        ra = e.headers.get("retry-after") if e.headers else None
        try:
            ra = float(ra) if ra is not None else None
        except ValueError:
            ra = None
        raise _Api(e.code, text, ra) from None
    except urllib.error.URLError as e:
        raise _Transport(str(e.reason), isinstance(e.reason, TimeoutError)) from None
    except TimeoutError as e:
        raise _Transport(f"timeout: {e}", True) from None
    except (OSError, ValueError) as e:  # resets, bad status lines, IncompleteRead
        raise _Transport(f"{type(e).__name__}: {e}", False) from None
    try:
        data = json.loads(raw)
    except ValueError:
        raise Failure("malformed response body") from None
    if not isinstance(data, dict):
        raise Failure("malformed response body")
    return data


# ----------------------------------------------------------------- budget


class Ledger:
    """Thread-safe spend cap: reserve the worst case, settle to the bill."""

    def __init__(self, cap: float):
        self.cap, self.spent, self.held = cap, 0.0, 0.0
        self._lock = threading.Lock()

    def reserve(self, amount: float) -> bool:
        with self._lock:
            if self.spent + self.held + amount > self.cap:
                return False
            self.held += amount
            return True

    def settle(self, reserved: float, actual: float) -> None:
        with self._lock:
            self.held -= reserved
            self.spent += actual

    def release(self, reserved: float) -> None:
        self.settle(reserved, 0.0)


class Breaker:
    """Opens after a run of consecutive transport failures; then no more calls."""

    def __init__(self, limit: int = 5):
        self.limit, self.run, self.open = limit, 0, False
        self._lock = threading.Lock()

    def success(self) -> None:
        with self._lock:
            self.run = 0

    def failure(self) -> None:
        with self._lock:
            self.run += 1
            if self.run >= self.limit:
                self.open = True


# ------------------------------------------------------------ model choice


def project(model: str, n_notes: int, user_tokens: float, system_tokens: float,
            rounds: float = 1.5, out_tokens: float = 300, writes: int = 8) -> float:
    """Projected US$ for n notes: system prompt cached, a share of second rounds."""
    inp, write, read, out = price(model)
    f = TOKEN_FACTOR.get(model, 1.0)
    calls = n_notes * rounds
    per_call = user_tokens * f * inp + system_tokens * f * read + out_tokens * out
    return (calls * per_call + writes * system_tokens * f * max(write, inp)) / 1e6


def choose(providers: set[str], n_notes: int, user_tokens: float, system_tokens: float,
           cap: float, override: str | None = None) -> list[str]:
    """Model chain, best first: the highest tier projected within half the cap.

    Ties go to the cheaper model, which is how the provider is picked when
    both keys are set. The rest of the fitting models are the fallbacks.
    """
    if override:
        return [override] if provider_of(override) in providers else []
    avail = [(m, t) for m, p, t, _ in MODELS if p in providers]
    if not avail:
        return []
    cost = {m: project(m, n_notes, user_tokens, system_tokens) for m, _ in avail}
    fit = sorted((m for m, _ in avail if cost[m] <= cap / 2),
                 key=lambda m: (-dict(avail)[m], cost[m]))
    return fit or [min(cost, key=cost.get)]


# ----------------------------------------------------------------- client


class LLM:
    """Ask one question with the model chain, fallbacks and the spend cap."""

    def __init__(self, chain: list[str], keys: dict[str, str], ledger: Ledger, deadline: float,
                 env=os.environ, timeout: float = TIMEOUT, max_out: int = MAX_OUT):
        self.chain, self.keys, self.ledger, self.deadline = list(chain), keys, ledger, deadline
        self.env, self.timeout, self.max_out = env, timeout, max_out
        self.urls = {"openai": env.get("CODER_OPENAI_URL") or OPENAI_URL,
                     "anthropic": env.get("CODER_ANTHROPIC_URL") or ANTHROPIC_URL}
        self.breaker = Breaker()
        self.stats: Counter = Counter()
        self.fixes: dict[str, dict] = {}  # model -> learned request fixes
        self.dead: set[str] = set()  # models or providers that cannot be used
        self._lock = threading.Lock()

    def can_call(self) -> bool:
        return (not self.breaker.open and time.monotonic() < self.deadline
                and any(self._usable(m) for m in self.chain))

    def _usable(self, m: str) -> bool:
        return m not in self.dead and provider_of(m) not in self.dead

    def _count(self, key: str) -> None:
        with self._lock:
            self.stats[key] += 1

    def ask(self, system: str, user: str) -> dict:
        """The parsed answer object, or Failure."""
        for model in self.chain:
            if not self._usable(model):
                continue
            try:
                return self._ask_model(model, system, user)
            except _NextModel:
                continue
        raise Failure("no usable model")

    # One model: 400 fixes, retries with backoff, spend accounting.
    def _ask_model(self, model: str, system: str, user: str) -> dict:
        prov = provider_of(model)
        inp, write, read, out = price(model)
        f = TOKEN_FACTOR.get(model, 1.0)
        reserve = (est_tokens(system + user) * f * max(inp, write) + self.max_out * out) / 1e6
        fixed = 0
        attempt = 0
        while True:
            if self.breaker.open:
                raise Failure("circuit open")
            if time.monotonic() >= self.deadline:
                raise Failure("deadline")
            with self._lock:
                fixes = dict(self.fixes.get(model, {}))
            url, headers, body = self._request(prov, model, system, user, fixes)
            if not self.ledger.reserve(reserve):
                self._count("budget_refused")
                raise Failure("budget")
            self._count("calls")
            try:
                data = _post(url, headers, body, self.timeout, self.env)
            except _Transport as e:
                # A timed-out request may still be billed; a refused one is not.
                if e.timed_out:
                    self.ledger.settle(reserve, reserve)
                else:
                    self.ledger.release(reserve)
                self.breaker.failure()
                self._count("transport_errors")
                attempt += 1
                if attempt >= RETRIES:
                    raise Failure(f"transport: {e}") from None
                self._sleep(min(2 ** attempt, 20) + random.random())
                continue
            except _Api as e:
                self.ledger.release(reserve)
                self.breaker.success()
                self._count(f"http_{e.status}")
                if e.status == 404:
                    with self._lock:
                        self.dead.add(model)
                    raise _NextModel() from None
                if e.status in (401, 403):
                    with self._lock:
                        self.dead.add(prov)
                    raise _NextModel() from None
                if e.status == 400:
                    fix = _fix_for(e.text, prov, model, fixes)
                    if fix is None or fixed >= 4:
                        raise Failure(f"bad request: {e}") from None
                    fixed += 1
                    with self._lock:
                        self.fixes.setdefault(model, {}).update(fix)
                    continue
                if e.status == 429 or e.status >= 500:
                    attempt += 1
                    if attempt >= RETRIES:
                        raise Failure(f"gave up: {e}") from None
                    wait = e.retry_after if e.retry_after is not None else 2 ** attempt
                    self._sleep(min(wait, 20) + random.random())
                    continue
                raise Failure(str(e)) from None
            except Failure:
                self.ledger.settle(reserve, reserve)  # malformed body, assume billed
                self.breaker.success()
                self._count("malformed")
                raise
            self.breaker.success()
            usage = _usage(prov, data)
            if usage is None:
                self.ledger.settle(reserve, reserve)
            else:
                fresh, w, r, o = usage
                # OpenAI does not report cache writes; charge fresh input at the higher price.
                fresh_price = max(inp, write) if prov == "openai" else inp
                self.ledger.settle(reserve, (fresh * fresh_price + w * write + r * read + o * out) / 1e6)
                with self._lock:
                    self.stats["in_tokens"] += fresh + w + r
                    self.stats["cached_tokens"] += r
                    self.stats["out_tokens"] += o
            try:
                answer = _answer(prov, data, fixes)
            except Failure:
                self._count("malformed")
                raise
            self._count("ok")
            return answer

    def _sleep(self, s: float) -> None:
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Failure("deadline")
        _pause(min(s, left))

    def _request(self, prov: str, model: str, system: str, user: str, fixes: dict):
        from .prompt import SCHEMA

        key = self.keys[prov]
        extra = dict(PARAMS.get(model, {}))
        if fixes.get("no_temperature"):
            extra.pop("temperature", None)
        if fixes.get("no_thinking"):
            extra.pop("thinking", None)
        if "effort" in fixes:
            if fixes["effort"] is None:
                extra.pop("reasoning_effort", None)
            else:
                extra["reasoning_effort"] = fixes["effort"]
        if prov == "openai":
            if fixes.get("json_object"):
                fmt = {"type": "json_object"}
                user = user + "\n\nReply with one JSON object with the keys: " + ", ".join(SCHEMA["required"]) + "."
            else:
                fmt = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": SCHEMA}}
            body = {"model": model, "messages": [{"role": "system", "content": system},
                                                 {"role": "user", "content": user}],
                    "response_format": fmt, fixes.get("tokens_field", "max_completion_tokens"): self.max_out}
            body.update(extra)
            return self.urls[prov], {"authorization": f"Bearer {key}"}, body
        sys_block = {"type": "text", "text": system}
        if not fixes.get("no_cache"):
            sys_block["cache_control"] = {"type": "ephemeral"}
        tool = {"name": "answer", "description": "Record the ICD-11 coding answer for the note.",
                "input_schema": SCHEMA}
        if not fixes.get("no_strict"):
            tool["strict"] = True
        body = {"model": model, "max_tokens": self.max_out, "system": [sys_block],
                "messages": [{"role": "user", "content": user}], "tools": [tool],
                "tool_choice": {"type": "auto"} if fixes.get("auto_tool") else {"type": "tool", "name": "answer"}}
        body.update(extra)
        return self.urls[prov], {"x-api-key": key, "anthropic-version": "2023-06-01"}, body


class _NextModel(Exception):
    pass


def _fix_for(text: str, prov: str, model: str, fixes: dict) -> dict | None:
    """The request change that a 400 asks for, or None when it names nothing we can fix."""
    try:
        err = json.loads(text).get("error") or {}
    except (ValueError, AttributeError):
        err = {}
    param = str(err.get("param") or "") if isinstance(err, dict) else ""
    msg = (param + " " + (str(err.get("message", "")) if isinstance(err, dict) else "") + " " + text).lower()
    if "max_tokens" in msg or "max_completion_tokens" in msg:
        if prov == "openai":
            cur = fixes.get("tokens_field", "max_completion_tokens")
            other = "max_tokens" if cur == "max_completion_tokens" else "max_completion_tokens"
            if not fixes.get("tokens_swapped"):
                return {"tokens_field": other, "tokens_swapped": True}
        return None
    if "temperature" in msg and "temperature" in PARAMS.get(model, {}) and not fixes.get("no_temperature"):
        return {"no_temperature": True}
    if "reasoning" in msg and "reasoning_effort" in PARAMS.get(model, {}):
        cur = fixes.get("effort", PARAMS[model]["reasoning_effort"])
        if cur is None:
            return None
        i = EFFORTS.index(cur) if cur in EFFORTS else len(EFFORTS) - 1
        return {"effort": EFFORTS[i + 1] if i + 1 < len(EFFORTS) else None}
    if "thinking" in msg and "thinking" in PARAMS.get(model, {}) and not fixes.get("no_thinking"):
        return {"no_thinking": True}
    if "tool_choice" in msg and prov == "anthropic" and not fixes.get("auto_tool"):
        return {"auto_tool": True}
    if "cache_control" in msg and prov == "anthropic" and not fixes.get("no_cache"):
        return {"no_cache": True}
    if "strict" in msg and prov == "anthropic" and not fixes.get("no_strict"):
        return {"no_strict": True}
    if ("response_format" in msg or "json_schema" in msg) and prov == "openai" and not fixes.get("json_object"):
        return {"json_object": True}
    return None


def _usage(prov: str, data: dict) -> tuple[int, int, int, int] | None:
    """(fresh input, cache write, cache read, output) tokens, None when missing."""
    u = data.get("usage")
    if not isinstance(u, dict):
        return None
    try:
        if prov == "openai":
            cached = int((u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
            return int(u["prompt_tokens"]) - cached, 0, cached, int(u["completion_tokens"])
        return (int(u["input_tokens"]), int(u.get("cache_creation_input_tokens") or 0),
                int(u.get("cache_read_input_tokens") or 0), int(u["output_tokens"]))
    except (KeyError, TypeError, ValueError):
        return None


_OBJ = re.compile(r"\{.*\}", re.S)


def _answer(prov: str, data: dict, fixes: dict) -> dict:
    if prov == "openai":
        try:
            choice = data["choices"][0]
            msg = choice["message"]
        except (KeyError, IndexError, TypeError):
            raise Failure("no choices") from None
        if msg.get("refusal"):
            raise Failure("refusal")
        if choice.get("finish_reason") == "length":
            raise Failure("output cut at max tokens")
        obj = _parse(msg.get("content"))
    else:
        if data.get("stop_reason") in ("refusal", "max_tokens"):
            raise Failure(f"stop_reason {data.get('stop_reason')}")
        blocks = data.get("content") if isinstance(data.get("content"), list) else []
        obj = next((b.get("input") for b in blocks if isinstance(b, dict) and b.get("type") == "tool_use"
                    and b.get("name") == "answer"), None)
        if obj is None:  # tool_choice auto: the model may answer in text
            obj = _parse("".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"))
    if not isinstance(obj, dict) or not isinstance(obj.get("codes"), list):
        raise Failure("answer without a codes list")
    return obj


def _parse(text) -> dict | None:
    if not isinstance(text, str):
        return None
    try:
        return json.loads(text)
    except ValueError:
        m = _OBJ.search(text)
        if m:
            try:
                return json.loads(m.group(0))
            except ValueError:
                return None
    return None
