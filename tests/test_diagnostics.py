"""Тесты диагностики и фильтра стабильности распознавателя.

Этап 0: раньше ошибки в _tick/_drain_engine молча глотались, а error.log
удалялся при каждом старте. Эти тесты фиксируют новое поведение.
"""
from voice_engine import VoiceEngine


def _engine_with_state():
    """Движок без микрофона и потока: нам нужен только _stable_delta."""
    e = VoiceEngine.__new__(VoiceEngine)
    e._prev_words = []
    e._emitted_len = 0
    return e


def test_stable_delta_emits_only_stabilized_prefix():
    e = _engine_with_state()
    assert e._stable_delta("привет мир") == ""
    assert e._stable_delta("привет мир это") == "привет мир"
    assert e._stable_delta("привет мир это") == "это"
    assert e._stable_delta("привет мир") == ""      # модель укоротила хвост


def test_log_error_writes_traceback(tmp_path, monkeypatch):
    import main
    target = tmp_path / "error.log"
    monkeypatch.setattr(main, "ERROR_LOG", target)
    main.log_error("тестовый сбой", ValueError("boom"))
    text = target.read_text(encoding="utf-8")
    assert "тестовый сбой" in text
    assert "ValueError" in text
    assert "boom" in text


def test_log_error_never_raises(tmp_path, monkeypatch):
    import main
    monkeypatch.setattr(main, "ERROR_LOG", tmp_path / "error.log")
    main.log_error("битый объект", object())
    main.log_error("без деталей")
    main.log_error("кортеж", (ValueError, ValueError("x"), None))


def test_rotation_keeps_tail_and_marks_cut(tmp_path, monkeypatch):
    import main
    p = tmp_path / "error.log"
    p.write_bytes(b"A" * 250_000 + "ХВОСТ".encode("utf-8"))
    monkeypatch.setattr(main, "ERROR_LOG", p)
    main._install_crash_log()
    data = p.read_bytes()
    assert len(data) <= main._ERROR_LOG_KEEP + 200
    assert "ХВОСТ".encode("utf-8") in data
    assert "ротация".encode("utf-8") in data


def test_error_log_is_not_deleted_on_start(tmp_path, monkeypatch):
    import main
    p = tmp_path / "error.log"
    p.write_text("старая ошибка", encoding="utf-8")
    monkeypatch.setattr(main, "ERROR_LOG", p)
    main._install_crash_log()
    assert "старая ошибка" in p.read_text(encoding="utf-8")


def test_paint_progress_safe_before_render_all():
    """Реальный баг, найденный при первом запуске exe: _apply_theme()
    зовёт _paint_progress() ДО _render_all(), где раньше создавался
    _painted_until. Метод должен переживать отсутствие состояния."""
    import main
    from word_matcher import WordMatcher

    class DummyText:
        def tag_remove(self, *a):
            pass

        def tag_add(self, *a):
            pass

    app = main.SuflerApp.__new__(main.SuflerApp)
    app.matcher = WordMatcher("привет мир")
    app.sections = []
    app.text = DummyText()
    # намеренно НЕ задаём _painted_until и _word_pos
    app._paint_progress(full=True)
    assert app._painted_until == 0
