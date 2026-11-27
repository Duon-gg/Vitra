import json
from unittest.mock import MagicMock, Mock

import pytest

from core import cloudflare
from core.engine import Direction


@pytest.mark.parametrize("result", [
    {"response": "Hello"},
    {"choices": [{"message": {"content": "Hello"}, "finish_reason": "stop"}]},
])
def test_translate_posts_original_to_sea_lion(monkeypatch, result):
    monkeypatch.setattr(cloudflare, "credentials", lambda: ("a" * 32, "secret"))
    transport = MagicMock()
    response = MagicMock()
    response.read.return_value = json.dumps({"success": True, "result": result}).encode()
    transport.return_value.__enter__.return_value = response
    monkeypatch.setattr(cloudflare, "urlopen", transport)
    assert cloudflare.translate("Xin chào", Direction.VI_EN) == "Hello"
    request = transport.call_args.args[0]
    assert request.full_url.endswith("/ai/run/@cf/aisingapore/gemma-sea-lion-v4-27b-it")
    assert request.get_header("Authorization") == "Bearer secret"
    messages = json.loads(request.data)["messages"]
    assert messages[-1] == {"role": "user", "content": "Xin chào"}
    assert "English" in messages[0]["content"]


def test_missing_credentials_never_calls_api(monkeypatch):
    monkeypatch.setattr(cloudflare, "credentials", lambda: None)
    transport = Mock()
    monkeypatch.setattr(cloudflare, "urlopen", transport)
    with pytest.raises(RuntimeError, match="Account ID"):
        cloudflare.translate("Hello", Direction.EN_VI)
    transport.assert_not_called()

def test_credentials_round_trip_in_windows_store(monkeypatch):
    from uuid import uuid4

    target = f"Vitra/test-{uuid4().hex}"
    monkeypatch.setattr(cloudflare, "CREDENTIAL", target)
    account = "a" * 32
    cloudflare.save_credentials(account, "test-token")
    try:
        assert cloudflare.credentials() == (account, "test-token")
    finally:
        cloudflare.win32cred.CredDelete(target, cloudflare.win32cred.CRED_TYPE_GENERIC)


@pytest.mark.parametrize(("rows", "used"), [
    ([], 0.0),
    ([{"sum": {"totalNeurons": 2.38}}], 2.38),
    ([{"sum": {"totalNeurons": 10500}}], 10500),
])
def test_usage_accounts_for_all_models_on_one_utc_date(monkeypatch, rows, used):
    from datetime import date

    monkeypatch.setattr(cloudflare, "credentials", lambda: ("a" * 32, "token"))
    transport = MagicMock()
    response = transport.return_value.__enter__.return_value
    response.read.return_value = json.dumps({"data": {"viewer": {"accounts": [
        {"aiInferenceAdaptiveGroups": rows}
    ]}}}).encode()
    monkeypatch.setattr(cloudflare, "urlopen", transport)
    assert cloudflare.daily_neurons(date(2026, 11, 28)) == used
    body = json.loads(transport.call_args.args[0].data)
    assert body["variables"]["day"] == "2026-11-28"
    assert "modelId" not in body["query"]


def test_usage_permission_error_is_not_zero(monkeypatch):
    from datetime import date

    monkeypatch.setattr(cloudflare, "credentials", lambda: ("a" * 32, "token"))
    transport = MagicMock()
    transport.return_value.__enter__.return_value.read.return_value = (
        b'{"data":null,"errors":[{"extensions":{"code":"authz"}}]}'
    )
    monkeypatch.setattr(cloudflare, "urlopen", transport)
    with pytest.raises(RuntimeError, match="Account Analytics"):
        cloudflare.daily_neurons(date(2026, 11, 28))


@pytest.mark.parametrize("offline", [False, True])
def test_selection_prefers_ai_and_falls_back_on_network_error(monkeypatch, offline):
    local = Mock(return_value="local")
    ai = Mock(side_effect=cloudflare.ConnectionUnavailable() if offline else None, return_value="online")
    monkeypatch.setattr(cloudflare, "translate", ai)
    monkeypatch.setattr(cloudflare.engine, "translate_text", local)
    result = cloudflare.translate_selection("original", Direction.EN_VI)
    assert result == (("local", False) if offline else ("online", True))
    ai.assert_called_once_with("original", Direction.EN_VI)
    if offline:
        local.assert_called_once_with("original", Direction.EN_VI)
    else:
        local.assert_not_called()


def test_token_error_is_reported_without_offline_retry(monkeypatch):
    monkeypatch.setattr(cloudflare, "translate", Mock(side_effect=RuntimeError("token")))
    local = Mock()
    monkeypatch.setattr(cloudflare.engine, "translate_text", local)
    with pytest.raises(RuntimeError, match="token"):
        cloudflare.translate_selection("original", Direction.EN_VI)
    local.assert_not_called()
