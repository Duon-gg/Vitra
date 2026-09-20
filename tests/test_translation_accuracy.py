from unittest.mock import patch

from core.engine import SmartSentencizer, TranslationService


def test_smart_sentencizer_preserves_abbreviations():
    sentencizer = SmartSentencizer()
    text = "Visit Dr. Smith at 10 A.M. on Elm St. He will explain e.g. python."
    sentences = sentencizer(text)
    # Shouldn't split inside Dr. or e.g. or St.
    assert len(sentences) <= 2
    full_joined = " ".join(sentences)
    assert "Dr." in full_joined
    assert "e.g." in full_joined


def test_smart_sentencizer_preserves_decimals():
    sentencizer = SmartSentencizer()
    text = "Version 3.14 is released. It fixes 99.9% of bugs."
    sentences = sentencizer(text)
    assert len(sentences) == 2
    assert "3.14" in sentences[0]
    assert "99.9%" in sentences[1]


def test_normalize_accentless_vietnamese():
    service = TranslationService()
    # "toi dang hoc tieng anh" -> "tôi đang học tiếng anh"
    result = service.normalize_accentless_vietnamese("toi dang hoc tieng anh")
    assert "tôi" in result
    assert "đang" in result
    assert "học" in result
    assert "tiếng" in result

    # Test casing preservation
    result_upper = service.normalize_accentless_vietnamese("TOI DANG HOC")
    assert result_upper == "TÔI ĐANG HỌC"

    result_title = service.normalize_accentless_vietnamese("Toi Dang Hoc")
    assert result_title == "Tôi Đang Học"


def test_protect_segments_glossary_word_boundary():
    service = TranslationService()
    with patch.dict("core.engine.config.config", {"glossary": {"car": "xe hơi"}}):
        text = "I bought a car and a red carpet."
        protected, replacements = service._protect_segments(text)
        restored = service._restore_segments(protected, replacements)
        # "car" should be replaced with "xe hơi", but "carpet" must remain "carpet"
        assert "xe hơi" in restored
        assert "carpet" in restored
        assert "xe hơipet" not in restored


def test_clean_translated_text():
    service = TranslationService()

    # Strips trailing period if source has no period
    cleaned = service._clean_translated_text("Hello world", "Xin chào thế giới.")
    assert cleaned == "Xin chào thế giới"

    # Keeps period if source had one
    cleaned = service._clean_translated_text("Hello world.", "Xin chào thế giới.")
    assert cleaned == "Xin chào thế giới."

    # Fixes spacing before punctuation
    cleaned = service._clean_translated_text("One, two", "Một , hai")
    assert cleaned == "Một, hai"

    # Retains ALL-CAPS
    cleaned = service._clean_translated_text("SETTINGS", "cài đặt")
    assert cleaned == "CÀI ĐẶT"

    # Retains leading and trailing whitespace
    cleaned = service._clean_translated_text("  hello  ", "  xin chào  ")
    assert cleaned == "  xin chào  "
