"""Разделы # должны совпадать с индексами слов пословного матчера."""
import config as cfg
from main import PAUSE_RE, SuflerApp
from word_matcher import WordMatcher

TEXT = """# Вступление
Привет мир это тест

<!-- pause 2s -->
# Основная часть
Дальше идёт текст
# Финал
Конец
"""


def test_section_word_indices_match_matcher():
    secs = cfg.section_word_indices(TEXT)
    m = WordMatcher(PAUSE_RE.sub("", TEXT))
    assert [title for title, _ in secs] == ["Вступление", "Основная часть", "Финал"]
    # индекс раздела указывает ровно на токен "#" в том же тексте
    for _, idx in secs:
        assert 0 <= idx < m.total_words
        assert m.tokens[idx].original_text == "#"


def test_pause_marker_does_not_shift_sections():
    with_pause = "# A\nслово\n<!-- pause 3s -->\n# B\nконец"
    without = "# A\nслово\n\n# B\nконец"
    assert [i for _, i in cfg.section_word_indices(with_pause)] == \
           [i for _, i in cfg.section_word_indices(without)]


def test_current_section_logic_without_gui():
    app = SuflerApp.__new__(SuflerApp)
    app.sections = [("A", 0), ("B", 5), ("C", 10)]
    app.matcher = WordMatcher(" ".join(["x"] * 15))
    app.matcher.set_index(7)
    assert app._current_section() == 1
    app.matcher.set_index(0)
    assert app._current_section() == 0
    app.matcher.set_index(14)
    assert app._current_section() == 2
