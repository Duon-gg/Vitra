"""Conservative checks for clock times and polarity in Vietnamese/English translations."""
import re

_PERIOD = r"a\.?m\.?|p\.?m\.?|sáng|trưa|chiều|tối|đêm|khuya|noon|midnight|nửa đêm|in the morning|in the afternoon|in the evening|at night"
_CLOCK = re.compile(
    rf"(?<![\w:])(?:(?P<h>[01]?\d|2[0-3])"
    rf"(?:(?::(?P<m>[0-5]\d)|\s*(?:giờ\s*|h)(?P<vm>[0-5]?\d|rưỡi)(?:\s*phút)?)"
    rf"(?:\s*(?P<period>{_PERIOD}))?|\s*(?:(?:giờ|h)\s*)?(?P<hperiod>{_PERIOD}))"
    rf"|(?P<word>midnight|noon|nửa đêm|(?:đến|tới|lúc|đúng|trước|sau) trưa))(?!(?:\w|:\d))", re.I
)


_VI_HOURS = ("không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín", "mười", "mười một", "mười hai")
_SPOKEN_HOUR = re.compile(r"\b(" + "|".join(reversed(_VI_HOURS)) + r")(?= giờ\b)")


_EN_HOURS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_HALF_PAST = re.compile(r"\bhalf past (" + "|".join(_EN_HOURS) + r")\b")


def _clocks(text: str) -> list[tuple[int, int, bool]]:
    times = []
    text = _SPOKEN_HOUR.sub(lambda m: str(_VI_HOURS.index(m[1])), text.casefold())
    text = _HALF_PAST.sub(lambda m: f"{_EN_HOURS.index(m[1])}:30", text)
    for match in _CLOCK.finditer(text):
        word = match["word"]
        if word:
            times.append((0 if word in {"midnight", "nửa đêm"} else 12, 0, True))
            continue
        digits = match["h"]
        hour = int(digits)
        minute = 30 if match["vm"] == "rưỡi" else int(match["m"] or match["vm"] or 0)
        period = (match["period"] or match["hperiod"] or "").replace(".", "")
        if not period and match["vm"] and re.search(r"(?:chờ|đợi|mất|trong|kéo dài)\s*$", text[:match.start()]):
            continue
        if period and hour <= 12:
            if period in {"pm", "chiều", "tối", "noon", "trưa", "in the afternoon", "in the evening"}:
                hour = hour % 12 + 12
            elif period in {"đêm", "khuya", "at night"} and 6 <= hour < 12:
                hour += 12
            else:
                hour %= 12
        times.append((hour, minute, bool(period) or hour > 12 or digits.startswith("0")))
    return times


def clock_mismatch(source: str, answer: str) -> bool:
    clocks = _clocks(source)
    if not clocks:
        return False
    translated = _clocks(answer)
    if len(translated) != len(clocks):
        return True
    for (h, m, definite), (other, minutes, specified) in zip(clocks, translated, strict=True):
        if m != minutes or (definite and (not specified or h != other)):
            return True
        if not definite and h % 12 != other % 12:
            return True
    return False


# Only compare polarity when the action and grammatical construction are identifiable.
# Equivalent rephrasings outside these patterns are left to the translator.
_ACTIONS = {
    "send": "send|gửi", "share": "share|chia sẻ", "open": "open|mở",
    "press": "press|nhấn|bấm", "delete": "delete|xóa|xoá", "forget": "forget|quên", "edit": "edit|modify|change|sửa",
}
_VERBS = {v: key for key, aliases in _ACTIONS.items() for v in aliases.split("|")}
_COMMAND = re.compile(
    r"^(?:(?:please|pls|you must|bạn phải|vui lòng|làm ơn|hãy)\s+)*"
    r"(?:(?P<negative>don't|dont|do not|never|đừng|chớ|không được)\s+)?"
    rf"(?P<verb>{'|'.join(_VERBS)})\b"
)


# Keep the object narrow: rejecting a proposal and rejecting its withdrawal
# express different positions. Leave quoted, hypothetical and nested claims alone.
_EN_TARGET = r"(?:(?:this|that|the|your|my|our) (?:proposal|plan|idea|suggestion)|it|this|that|you)"
_VI_TARGET = r"(?:(?:đề xuất|kế hoạch|ý tưởng|kiến nghị)(?: này| đó| ấy)?|việc này|điều đó|bạn)"
_VI_SUBJECT = r"(?:tôi|mình|tớ)(?: hoàn toàn)? "
_AGAINST = re.compile(
    rf"(?:i (?:disagree(?: with)?|oppose|object to|(?:don't|do not) (?:agree(?: with)?|back|support)|"
    rf"(?:can't|cannot) support)|i(?:'m| am) against)(?: {_EN_TARGET})?"
    rf"|{_VI_SUBJECT}(?:không (?:đồng ý|tán thành|ủng hộ)|phản đối)(?:(?: với)? {_VI_TARGET})?"
)
_IN_FAVOR = re.compile(
    rf"(?:i (?:agree(?: with)?|(?:fully )?(?:support|back|endorse)|stand behind)|"
    rf"i(?:'m| am) (?:all for|(?:fully )?behind|in favou?r of))(?: {_EN_TARGET})?"
    rf"|{_EN_TARGET} (?:has my (?:full )?(?:support|backing)|gets (?:a thumbs[- ]up from me|my vote))"
    rf"|{_VI_SUBJECT}(?:đồng ý|tán thành|ủng hộ)(?:(?: với)? {_VI_TARGET})?"
    rf"|{_VI_TARGET} được (?:tôi|mình|tớ) ủng hộ"
)


def _polarity(text: str) -> tuple[str, bool] | None:
    text = text.casefold().strip().replace("’", "'")
    # Avoid guessing which clause a negative scopes over.
    if re.search(r"[,?;]|\b(?:unless|except|trừ khi)\b", text):
        return None
    if re.match(r"^(?:please )?(?:keep (?:it|this) to yourself|giữ (?:kín|bí mật))(?:[.!]|$)", text):
        return "share", False
    command = _COMMAND.match(text)
    if command:
        complement = text[command.end():].lstrip()
        if re.search(r"\b(?:nothing|nobody|no one|no longer|no|không|chưa)\b", complement):
            return None
        return _VERBS[command["verb"]], not bool(command["negative"])
    statement = re.sub(r"^(?:but|nhưng)\s+", "", text.rstrip(".! "))
    if _AGAINST.fullmatch(statement):
        return "agree", False
    if _IN_FAVOR.fullmatch(statement):
        return "agree", True
    if re.match(r"^(?:i (?:haven't|have not) received|(?:tôi|mình|tớ) (?:vẫn )?chưa nhận)\b", text):
        return "receive", False
    if re.match(r"^(?:i(?:'ve| have) received|(?:tôi|mình|tớ) đã nhận)\b", text):
        return "receive", True
    return None


def reversed_polarity(source: str, answer: str) -> bool:
    source_parts = re.split(r"[,;]", source)
    answer_parts = re.split(r"[,;]", answer)
    if len(source_parts) != len(answer_parts):
        return False
    for left, right in zip(source_parts, answer_parts, strict=True):
        original, result = _polarity(left), _polarity(right)
        if original is None or result is None or original[0] != result[0] or original[1] == result[1]:
            continue
        if original[0] == "agree" and len(source_parts) > 1 and any(
            _polarity(part) is None for part in (*source_parts, *answer_parts)
        ):
            # An implicit subject in another clause may refer to a different target.
            continue
        # Reordering "do not send A, send B" can legitimately switch clause polarity.
        if len(source_parts) > 1 and any(
            other and other[0] == original[0] and other[1] != original[1]
            for other in map(_polarity, source_parts)
        ):
            continue
        return True
    return False
