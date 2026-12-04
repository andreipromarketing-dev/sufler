"""Тесты пословного сопоставления — самая хрупкая часть суфлёра.

Запуск: python -m pytest tests -q
"""
from word_matcher import WordMatcher, levenshtein_similarity, normalize_ru


def test_normalize_ru():
    assert normalize_ru("Привет, ЁЖИК!") == "привет ежик"
    assert normalize_ru("  много   пробелов  ") == "много пробелов"
    assert normalize_ru("") == ""
    assert normalize_ru("Цифры 42 и Latin") == "цифры 42 и latin"


def test_levenshtein_similarity():
    assert levenshtein_similarity("кот", "кот") == 1.0
    assert levenshtein_similarity("", "") == 1.0
    assert levenshtein_similarity("кот", "") == 0.0
    assert 0.5 < levenshtein_similarity("привет", "привт") < 1.0


def test_load_script_counts_words():
    m = WordMatcher("Привет мир\nЭто тест")
    assert m.total_words == 4
    assert m.current_index == 0
    assert m.tokens[0].clean_text == "привет"
    assert m.tokens[2].line_number == 1


def test_match_moves_cursor_forward():
    m = WordMatcher("привет мир это тест суфлёр работает")
    assert m.match_spoken_phrase("привет мир") == 2
    assert m.match_spoken_phrase("это тест") == 4


def test_match_never_moves_backward():
    m = WordMatcher("привет мир это тест суфлёр работает")
    m.match_spoken_phrase("привет мир")
    m.match_spoken_phrase("это тест")
    before = m.current_index
    m.match_spoken_phrase("привет мир")   # уже прочитанное
    assert m.current_index >= before


def test_empty_phrase_does_nothing():
    m = WordMatcher("привет мир")
    assert m.match_spoken_phrase("") is None
    assert m.match_spoken_phrase("   ") is None
    assert m.current_index == 0


def test_resync_search_finds_far_phrase():
    words = ["слово"] * 50 + ["уникальная", "контрольная", "фраза"] + ["хвост"] * 10
    m = WordMatcher(" ".join(words))
    found = m.resync_search("уникальная контрольная фраза")
    assert found == 53


def test_reset_and_set_index_clamp():
    m = WordMatcher("раз два три")
    m.set_index(99)
    assert m.current_index == 3
    m.reset_progress()
    assert m.current_index == 0
    m.set_index(-5)
    assert m.current_index == 0
