import json
import os
import re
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
    ai.assert_called_once_with("original", Direction.EN_VI, None)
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

def test_styles_only_change_vi_en_instruction(monkeypatch):
    monkeypatch.setattr(cloudflare, "credentials", lambda: ("a" * 32, "test"))
    transport = MagicMock()
    transport.return_value.__enter__.return_value.read.return_value = b'{"success":true,"result":{"response":"ok"}}'
    monkeypatch.setattr(cloudflare, "urlopen", transport)
    source = "Ở đây ồn vãi."
    def instruction(direction, style=None):
        cloudflare.translate(source, direction, style)
        messages = json.loads(transport.call_args.args[0].data)["messages"]
        assert messages[-1]["content"] == source
        return messages[0]["content"]

    natural = instruction(Direction.VI_EN)
    assert natural == instruction(Direction.VI_EN, "Tự nhiên")
    assert "lmk" in instruction(Direction.VI_EN, "Chat viết tắt")
    monkeypatch.setitem(cloudflare.config.config, "vi_en_style", "Gang Gang")
    gang = instruction(Direction.VI_EN)
    assert all(word in gang for word in ("fk", " tf ", " af ", "no cap", "receipts"))
    assert natural != gang
    assert instruction(Direction.EN_VI) == instruction(Direction.EN_VI, "Chat viết tắt")
    assert "slang" not in instruction(Direction.EN_VI)


@pytest.mark.skipif(os.environ.get("VITRA_TEST_LIVE_AI") != "1", reason="Calls Workers AI")
def test_gang_gang_neutral_question_stays_one_question():
    answer = cloudflare.translate("tại sao lại là như thế vậy", Direction.VI_EN, "Gang Gang")
    assert re.fullmatch(r"(?:why\b|how come\b)[^?!.]*\?", answer, re.IGNORECASE), answer
    assert not re.search(r"\b(lmk|idk|btw|let me know|just wondering)\b|🤔", answer, re.IGNORECASE), answer


@pytest.mark.skipif(os.environ.get("VITRA_TEST_LIVE_AI") != "1", reason="Calls Workers AI")
def test_chat_shorthand_preserves_a_question_without_extending_it():
    question = cloudflare.translate("làm sao bạn quen được họ", Direction.VI_EN, "Chat viết tắt")
    assert re.fullmatch(r"how\b[^?!.\n]*\?", question, re.IGNORECASE), question
    assert not re.search(r"\b(lmk|idk|btw|personal|sharing)\b|:blush:|😊", question, re.IGNORECASE), question
    request = cloudflare.translate("Khi nào có kết quả thì nhắn mình biết nhé.", Direction.VI_EN, "Chat viết tắt")
    assert re.search(r"\b(lmk|let me know|text me|message me)\b", request, re.IGNORECASE), request

@pytest.mark.skipif(os.environ.get("VITRA_TEST_LIVE_AI") != "1", reason="Calls Workers AI")
def test_en_vi_short_reaction_returns_one_translation():
    answer = cloudflare.translate("That’s ridiculous", Direction.EN_VI)
    assert re.search(r"[À-ỹ]", answer), answer
    assert not re.search(r"[/()\n]|depending on|context|translation|ngữ cảnh|có thể dịch", answer, re.I), answer


@pytest.mark.parametrize(("source", "raw", "expected"), [
    ("I gotta sleep at AM", "Tôi phải ngủ vào buổi sáng. (hoặc Tôi phải đi ngủ vào buổi sáng.)",
     "Tôi phải ngủ vào buổi sáng."),
    ("Sleep now or later.", "Ngủ ngay. (Hoặc để sau.)", "Ngủ ngay. (Hoặc để sau.)"),
    ("Sleep now (or later).", "Ngủ ngay (hoặc để sau).", "Ngủ ngay (hoặc để sau)."),
])
def test_en_vi_preserves_only_source_alternatives(monkeypatch, source, raw, expected):
    monkeypatch.setattr(cloudflare, "credentials", lambda: ("a" * 32, "test"))
    transport = MagicMock()
    transport.return_value.__enter__.return_value.read.return_value = json.dumps(
        {"success": True, "result": {"response": raw}}
    ).encode()
    monkeypatch.setattr(cloudflare, "urlopen", transport)
    assert cloudflare.translate(source, Direction.EN_VI) == expected


def test_multiline_retries_from_source_and_keeps_blank_lines(monkeypatch):
    monkeypatch.setattr(cloudflare, "credentials", lambda: ("a" * 32, "test"))
    ask = Mock(side_effect=[
        "[2] Do you understand?",
        "[1] Keep {name}.\n[2] Do you understand?",
    ])
    monkeypatch.setattr(cloudflare, "_request_translation", ask)
    source = "Giữ {name}.\r\n\r\nBạn hiểu chứ?"
    assert cloudflare.translate(source, Direction.VI_EN) == "Keep {name}.\r\n\r\nDo you understand?"
    assert ask.call_count == 2
    assert ask.call_args_list[0].args[-1] == ask.call_args_list[1].args[-1]


def test_two_bad_results_raise_without_returning_partial_translation(monkeypatch):
    monkeypatch.setattr(cloudflare, "credentials", lambda: ("a" * 32, "test"))
    ask = Mock(return_value="Send it before 5:30.")
    monkeypatch.setattr(cloudflare, "_request_translation", ask)
    with pytest.raises(RuntimeError, match="nội dung gốc"):
        cloudflare.translate("Gửi trước 17:30.", Direction.VI_EN)
    assert ask.call_count == 2


@pytest.mark.parametrize(("source", "answer", "valid"), [
    ("Gửi trước 17:30.", "Send before 5:30 PM.", True),
    ("Giữ {name} và {date}.", "Keep {date}.", False),
    ("If you see STOP, stop.", "Dịch tin nhắn của người dùng thành tiếng Việt.", False),
    ("Cũng được.", "Okay. / Sure.", False),
    ("Mai mình mới trả lời được.", "I can reply tomorrow.", False),
    ("I gotta sleep at AM", "Tôi phải ngủ lúc sáng rồi.", False),
    ("Select yes/no to continue.", "Có/không để tiếp tục?", False),
    ("Chọn A / B", "Pick A / B", True),
])
def test_translation_fidelity_checks(source, answer, valid):
    assert (not cloudflare._translation_issue(source, answer)) == valid


@pytest.mark.parametrize(("source", "answer", "valid"), [
    ("Gửi trước 17:30.", "Send before 5:30 PM.", True),
    ("Meet at 17:30.", "Hẹn lúc 5 giờ 30 chiều.", True),
    ("Meet at 17:30.", "Hẹn lúc 5 giờ 30.", False),
    ("Gửi trước 12:30 chiều.", "Send before 12:30 AM.", False),
    ("12:30 AM", "00:30", True),
    ("Meet at midnight.", "Hẹn lúc 12 giờ trưa.", False),
    ("Meet at noon.", "Hẹn lúc 12 giờ trưa.", True),
    ("From 08:30 to 17:30.", "Từ 8:30 sáng đến 5:30 chiều.", True),
    ("From 08:30 to 17:30.", "Từ 17:30 đến 08:30.", False),
    ("Wait 2 hours.", "Đợi 2 giờ.", True),
    ("Gặp lúc 2 giờ sáng.", "Meet at 2am.", True),
    ("Gặp lúc 2 giờ sáng.", "Meet at 2pm.", False),
    ("Đừng gửi {name}.", "Send {name}.", False),
    ("Đừng gửi.", "Keep it to yourself.", True),
    ("Đừng gửi mã.", "Never send the code.", True),
    ("Don't send the code.", "Hãy gửi mã.", False),
    ("Please keep the file.", "Vui lòng giữ lại tệp.", True),
    ("Đừng quên mang ví.", "Remember to bring your wallet.", True),
    ("Đừng quên mang ví.", "Forget your wallet.", False),
    ("Don't open the file.", "Mở tệp.", False),
    ("Gửi tệp.", "Don't send the file.", False),
    ("Tôi không đồng ý.", "I agree.", False),
    ("Tôi không đồng ý.", "I disagree.", True),
    ("I disagree.", "Tôi đồng ý.", False),
    ("Tôi chưa nhận được mã.", "I've received the code.", False),
    ("I haven't received it yet.", "Tôi vẫn chưa nhận được.", True),
    ("Đừng gửi mã.", "Send nothing.", True),
    ("Đừng gửi mã.", "Please don't send it.", True),
])
def test_clock_and_negation(source, answer, valid):
    assert (not cloudflare._translation_issue(source, answer)) == valid


@pytest.mark.parametrize(("source", "answer", "valid"), [
    ("I can wait until noon.", "Tôi đợi được đến trưa.", True),
    ("17:30", "5 giờ rưỡi chiều", True),
    ("17:30", "5:30 in the afternoon", True),
    ("07:15", "7:15 p.m.", False),
    ("12 giờ đêm", "12:00 noon", False),
    ("23:00", "11 at night", True),
    ("Keep it to yourself.", "Chia sẻ.", False),
    ("Đừng chia sẻ.", "Keep this to yourself.", True),
])
def test_more_equivalent_or_reversed_readings(source, answer, valid):
    assert (not cloudflare._translation_issue(source, answer)) == valid


@pytest.mark.parametrize(("source", "answer", "valid"), [
    ("Đừng gửi mã.", "You must send the code.", False),
    ("Đừng gửi bản cũ, gửi bản mới.", "Send the new version, not the old one.", True),
    ("Don't press the red button.", "Hãy nhấn nút đỏ.", False),
    ("The train leaves at 17:30.", "Tàu khởi hành lúc năm giờ rưỡi chiều.", True),
    ("We meet at 7:00 in the morning.", "Gặp nhau lúc 07:00.", True),
    ("Gửi lúc 00:15.", "Send it at 12:15 PM.", False),
    ("Chờ 2 giờ 30 phút.", "Wait two and a half hours.", True),
    ("Hẹn lúc 17:30.", "Let's meet at half past five in the afternoon.", True),
    ("Đừng gửi bản nháp, hãy đợi tôi duyệt.", "Send the draft, then wait for my approval.", False),
])
def test_commands_and_spoken_time(source, answer, valid):
    assert (not cloudflare._translation_issue(source, answer)) == valid


@pytest.mark.parametrize(("source", "answer", "valid"), [
    ("Tôi không đồng ý với đề xuất này.", "This proposal has my full support.", False),
    ("Mình phản đối kế hoạch đó.", "I'm fully behind that plan.", False),
    ("Tớ không tán thành ý tưởng này.", "I'm all for this idea.", False),
    ("Đề xuất này được tôi ủng hộ.", "I oppose this proposal.", False),
    ("I don't back this plan.", "Tôi hoàn toàn ủng hộ kế hoạch này.", False),
    ("This proposal has my support.", "Tôi không tán thành đề xuất này.", False),
    ("Tôi không đồng ý với đề xuất này.", "I can't support this proposal.", True),
    ("Tôi phản đối kế hoạch đó.", "I'm against that plan.", True),
    ("Tôi tán thành ý tưởng này.", "I'm in favor of this idea.", True),
    ("Tôi không phản đối kế hoạch này.", "I don't oppose this plan.", True),
    ("Tôi chưa quyết định có ủng hộ hay không.", "I haven't decided whether to support it.", True),
    ("Tôi không đồng ý, nhưng vẫn ủng hộ bạn.", "I disagree, but you still have my support.", True),
    ("Dù ủng hộ bạn, tôi không đồng ý với kế hoạch.", "I disagree with the plan, but I support you.", True),
    ("Tôi không đồng ý rằng chúng ta nên phản đối đề xuất.", "I disagree that we should oppose the proposal.", True),
    ("Tôi không đồng ý với việc bác bỏ kế hoạch này.", "I support this plan.", True),
    ("Bạn ủng hộ đề xuất này à?", "Do you support this proposal?", True),
    ("Cô ấy nói rằng tôi phản đối.", "She said I was against it.", True),
    ("I agree.", "Tôi không đồng ý.", False),
    ("Tôi phản đối ý tưởng đó.", "That idea gets a thumbs-up from me.", False),
    ("Tôi phản đối kế hoạch đó.", "That plan gets my vote.", False),
    ("I stand behind the idea.", "Tớ không tán thành ý tưởng đó.", False),
    ("Mình không đồng ý với kế hoạch.", "That plan has my full backing.", False),
    ("Tôi phản đối kế hoạch đó, nhưng tôi ủng hộ ý tưởng này.",
     "I support this idea, but I oppose that plan.", True),
    ("Tôi ủng hộ bạn nếu bạn sửa kế hoạch.", "I'll support you if you change the plan.", True),
    ("Tôi không đồng ý với lời cô ấy nói.", "I disagree with what she said.", True),
    ("I am in favour of the proposal.", "Mình phản đối đề xuất đó.", False),
])
def test_agreement_and_support(source, answer, valid):
    assert (not cloudflare._translation_issue(source, answer)) == valid


def test_retry_corrects_reversed_stance_from_original(monkeypatch):
    monkeypatch.setattr(cloudflare, "credentials", lambda: ("a" * 32, "test"))
    request = Mock(side_effect=["This proposal has my full support.", "I disagree with this proposal."])
    monkeypatch.setattr(cloudflare, "_request_translation", request)
    source = "Tôi không đồng ý với đề xuất này."
    assert cloudflare.translate(source, Direction.VI_EN) == "I disagree with this proposal."
    assert [call.args[-1] for call in request.call_args_list] == [source, source]
