"""The API clients against a local mock: success, fallbacks, retries, spend cap."""
import json
import time
import urllib.request

import pytest

from coder import llm as L
from tests.mock_api import MockAPI, anthropic_reply, answer_obj, openai_reply

SYSTEM = "system prompt " * 50
USER = "Clinical note:\n<<<\nDx: hypertension\n>>>\n"
FAR = 1e12  # a deadline that never comes


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(L, "_pause", lambda s: None)
    m = MockAPI()
    yield m
    m.close()


def client(api, chain, cap=0.9, deadline=FAR, timeout=5.0, **env):
    env = {"CODER_OPENAI_URL": api.openai_url, "CODER_ANTHROPIC_URL": api.anthropic_url, **env}
    keys = {"openai": "sk-test", "anthropic": "sk-ant-test"}
    return L.LLM(chain, keys, L.Ledger(cap), deadline, env=env, timeout=timeout)


def test_openai_strict_schema_and_usage(api):
    api.steps.append({"body": openai_reply(answer_obj(["BA00.Z"]), prompt_tokens=2000, cached=1500,
                                           completion=100)})
    c = client(api, ["gpt-6-luna"])
    assert c.ask(SYSTEM, USER)["codes"] == ["BA00.Z"]
    path, headers, body = api.requests[0]
    headers = {k.lower(): v for k, v in headers.items()}
    assert path == "/openai" and headers["authorization"] == "Bearer sk-test"
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert body["max_completion_tokens"] == L.MAX_OUT and body["reasoning_effort"] == "none"
    assert "temperature" not in body
    # 500 fresh at the cache-write price, 1500 cached reads, 100 out.
    assert c.ledger.spent == pytest.approx((500 * 0.125 + 1500 * 0.01 + 100 * 0.50) / 1e6)
    assert c.ledger.held == pytest.approx(0)


def test_anthropic_forced_tool_and_cache(api):
    api.steps.append({"body": anthropic_reply(answer_obj(["CA40.Z"]), inp=300, write=0, read=2000, out=80)})
    c = client(api, ["claude-haiku-5-5"])
    assert c.ask(SYSTEM, USER)["codes"] == ["CA40.Z"]
    path, headers, body = api.requests[0]
    headers = {k.lower(): v for k, v in headers.items()}
    assert path == "/anthropic" and headers["x-api-key"] == "sk-ant-test"
    assert headers["anthropic-version"] == "2023-06-01"
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert body["tool_choice"] == {"type": "tool", "name": "answer"}
    assert body["tools"][0]["strict"] is True and body["tools"][0]["input_schema"]["required"]
    assert body["thinking"] == {"type": "disabled"} and "temperature" not in body
    assert c.ledger.spent == pytest.approx((300 * 0.10 + 2000 * 0.01 + 80 * 0.50) / 1e6)
    assert c.stats["cached_tokens"] == 2000


def test_404_moves_to_next_model(api):
    api.steps.append({"status": 404, "body": {"error": {"message": "model not found"}}})
    c = client(api, ["gpt-6-luna", "claude-haiku-5-5"])
    assert c.ask(SYSTEM, USER)["codes"] == ["BA00.Z"]
    assert [p for p, _, _ in api.requests] == ["/openai", "/anthropic"]
    assert "gpt-6-luna" in c.dead
    c.ask(SYSTEM, USER)  # the dead model is not tried again
    assert api.requests[-1][0] == "/anthropic"


def test_401_drops_the_provider(api):
    api.steps.append({"status": 401, "body": {"error": {"message": "bad key"}}})
    c = client(api, ["gpt-6-luna", "gpt-5.6-luna", "claude-haiku-5-5"])
    c.ask(SYSTEM, USER)
    assert [p for p, _, _ in api.requests] == ["/openai", "/anthropic"]


@pytest.mark.parametrize("model,error,check", [
    ("gpt-4.1-mini", {"message": "Unsupported value: 'temperature' does not support 0", "param": "temperature"},
     lambda b: "temperature" not in b),
    ("gpt-6-luna", {"message": "Unsupported parameter: 'max_completion_tokens'. Use 'max_tokens' instead.",
                    "param": "max_completion_tokens"},
     lambda b: b.get("max_tokens") == L.MAX_OUT and "max_completion_tokens" not in b),
    ("gpt-6-luna", {"message": "Unsupported value: 'reasoning_effort' does not support 'none'",
                    "param": "reasoning_effort"},
     lambda b: b["reasoning_effort"] == "minimal"),
    ("claude-haiku-5-5", {"message": "thinking: disabled is not supported"}, lambda b: "thinking" not in b),
])
def test_400_param_fix_is_retried_and_learned(api, model, error, check):
    api.steps.append({"status": 400, "body": {"error": error}})
    c = client(api, [model])
    assert c.ask(SYSTEM, USER)["codes"] == ["BA00.Z"]
    assert len(api.requests) == 2 and check(api.requests[1][2])
    c.ask(SYSTEM, USER)  # the fix sticks for this model
    assert len(api.requests) == 3 and check(api.requests[2][2])


def test_400_without_a_known_param_fails(api):
    api.steps.append({"status": 400, "body": {"error": {"message": "prompt is too long"}}})
    with pytest.raises(L.Failure):
        client(api, ["gpt-6-luna"]).ask(SYSTEM, USER)
    assert len(api.requests) == 1


def test_429_then_success(api):
    api.steps += [{"status": 429, "headers": {"retry-after": "0"}, "body": {}},
                  {"status": 529, "body": {}}]
    c = client(api, ["claude-haiku-5-5"])
    assert c.ask(SYSTEM, USER)["codes"] == ["BA00.Z"]
    assert len(api.requests) == 3 and c.stats["http_429"] == 1 and c.stats["http_529"] == 1


def test_5xx_gives_up_after_retries(api):
    api.steps += [{"status": 503, "body": {}}] * L.RETRIES
    c = client(api, ["gpt-6-luna"])
    with pytest.raises(L.Failure):
        c.ask(SYSTEM, USER)
    assert len(api.requests) == L.RETRIES and c.ledger.spent == 0 and c.ledger.held == pytest.approx(0)


def test_timeout_is_charged_and_opens_the_breaker(api):
    api.steps += [{"delay": 1.0, "body": {}}] * L.RETRIES
    c = client(api, ["gpt-6-luna"], timeout=0.2)
    t = time.monotonic()
    with pytest.raises(L.Failure):
        c.ask(SYSTEM, USER)
    assert time.monotonic() - t < 5
    assert c.stats["transport_errors"] == L.RETRIES and c.breaker.open and not c.can_call()
    assert c.ledger.spent > 0 and c.ledger.held == pytest.approx(0)  # a timed-out call may be billed
    with pytest.raises(L.Failure, match="circuit"):
        c.ask(SYSTEM, USER)


def test_malformed_body_fails(api):
    api.steps.append({"raw": b"<html>gateway</html>"})
    api.steps.append({"body": {"choices": []}})
    c = client(api, ["gpt-6-luna"])
    for _ in range(2):
        with pytest.raises(L.Failure):
            c.ask(SYSTEM, USER)
    assert c.stats["malformed"] == 2


def test_refusal_and_cut_output_fail(api):
    api.steps.append({"body": {"choices": [{"finish_reason": "stop", "message": {"refusal": "no"}}]}})
    api.steps.append({"body": {"stop_reason": "max_tokens", "content": []}})
    with pytest.raises(L.Failure):
        client(api, ["gpt-6-luna"]).ask(SYSTEM, USER)
    with pytest.raises(L.Failure):
        client(api, ["claude-haiku-5-5"]).ask(SYSTEM, USER)


def test_missing_usage_is_charged_at_the_reservation(api):
    api.steps.append({"body": {"choices": [{"finish_reason": "stop",
                                            "message": {"content": json.dumps(answer_obj(["X"]))}}]}})
    c = client(api, ["gpt-6-luna"])
    c.ask(SYSTEM, USER)
    assert c.ledger.spent > (L.MAX_OUT * 0.50) / 1e6


def test_budget_refusal_sends_nothing(api):
    c = client(api, ["gpt-6-luna"], cap=1e-6)
    with pytest.raises(L.Failure, match="budget"):
        c.ask(SYSTEM, USER)
    assert api.requests == [] and c.stats["budget_refused"] == 1


def test_ledger_never_exceeds_cap_under_threads():
    from concurrent.futures import ThreadPoolExecutor

    led = L.Ledger(1.0)

    def one(_):
        if led.reserve(0.3):
            led.settle(0.3, 0.25)
            return 1
        return 0

    with ThreadPoolExecutor(8) as ex:
        n = sum(ex.map(one, range(100)))
    assert led.spent <= 1.0 and n == 3  # the fourth would need 0.75 + 0.3 > 1


def test_deadline_stops_new_calls(api):
    c = client(api, ["gpt-6-luna"], deadline=time.monotonic() - 1)
    with pytest.raises(L.Failure, match="deadline"):
        c.ask(SYSTEM, USER)
    assert api.requests == [] and not c.can_call()


def test_base_url_variables_are_ignored(api):
    keys = {"openai": "k", "anthropic": "k"}
    env = {"OPENAI_BASE_URL": "http://127.0.0.1:1/x", "ANTHROPIC_BASE_URL": "http://127.0.0.1:1/y"}
    c = L.LLM(["gpt-6-luna"], keys, L.Ledger(1), FAR, env=env)
    assert c.urls == {"openai": L.OPENAI_URL, "anthropic": L.ANTHROPIC_URL}
    assert L.OPENAI_URL.startswith("https://api.openai.com/")
    assert L.ANTHROPIC_URL.startswith("https://api.anthropic.com/")


def test_proxy_selection():
    url = L.ANTHROPIC_URL
    assert L.proxy_for(url, {}) is None
    assert L.proxy_for(url, {"HTTPS_PROXY": "http://p:3128"}) == "http://p:3128"
    assert L.proxy_for(url, {"https_proxy": "p:3128"}) == "http://p:3128"
    assert L.proxy_for(url, {"HTTPS_PROXY": "http://p:3128", "NO_PROXY": "localhost, .anthropic.com"}) is None
    assert L.proxy_for(url, {"HTTPS_PROXY": "http://p:3128", "no_proxy": "*"}) is None
    assert L.proxy_for(url, {"HTTPS_PROXY": "http://p:3128", "NO_PROXY": "openai.com"}) == "http://p:3128"
    assert L.proxy_for("http://127.0.0.1:8/x", {"HTTPS_PROXY": "http://p:3128"}) is None


def test_opener_uses_only_the_explicit_proxy(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://wrong:1")

    def proxies(opener):
        return [h.proxies for h in opener.handlers if isinstance(h, urllib.request.ProxyHandler)]

    assert proxies(L.opener_for(L.OPENAI_URL, {"HTTPS_PROXY": "http://p:3128"})) == [{"https": "http://p:3128"}]
    # An empty handler registers no proxy methods, and it replaces the default one that reads the env.
    assert proxies(L.opener_for(L.OPENAI_URL, {})) == []


def test_unreachable_proxy_is_detected_fast():
    t = time.monotonic()
    assert not L.reachable(L.OPENAI_URL, {"HTTPS_PROXY": "http://127.0.0.1:9"}, timeout=2)
    assert time.monotonic() - t < 5


def test_model_choice():
    # Both keys: the best tier that fits, the cheaper provider on a tie.
    chain = L.choose({"openai", "anthropic"}, 300, 1500, 3500, 0.9)
    assert chain[0] in ("gpt-6-luna", "claude-haiku-5-5") and "gpt-6.1-terra" not in chain
    assert L.choose({"anthropic"}, 300, 1500, 3500, 0.9)[0] == "claude-haiku-5-5"
    # A handful of notes leaves room for the top tier.
    assert L.choose({"openai"}, 10, 1500, 3500, 0.9)[0] == "gpt-6.1-terra"
    # Nothing fits: the cheapest model, capped by the ledger.
    assert L.choose({"anthropic"}, 10 ** 6, 1500, 3500, 0.9) == ["claude-haiku-5-5"]
    assert L.choose(set(), 300, 1500, 3500, 0.9) == []
    assert L.choose({"openai"}, 300, 1500, 3500, 0.9, override="gpt-9") == ["gpt-9"]
    assert L.price("gpt-9") == L.UNKNOWN_PRICE


def test_reservation_estimate_is_high():
    en = "Patient with essential hypertension, on amlodipine. " * 20
    zh = "患者高血压病史十年，规律服用氨氯地平。" * 20
    assert L.est_tokens(en) > len(en) / 4 and L.est_tokens(zh) >= len(zh)
