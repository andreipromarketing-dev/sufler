"""Настройки: валидация, атомарная запись, автосохранение сценария."""
import config as cfg


def test_sanitize_returns_defaults_for_garbage():
    assert cfg.sanitize(None) == cfg.DEFAULTS
    assert cfg.sanitize("мусор") == cfg.DEFAULTS
    assert cfg.sanitize([]) == cfg.DEFAULTS


def test_sanitize_clamps_and_drops_unknown():
    c = cfg.sanitize({
        "speed": 9999,
        "font_size": 1,
        "theme": "Неизвестная",
        "autohide": "да",          # не bool -> остаётся дефолт
        "лишний_ключ": 42,
    })
    assert c["speed"] == 220
    assert c["font_size"] == 16
    assert c["theme"] == "Кино"
    assert c["autohide"] is True
    assert "лишний_ключ" not in c


def test_save_and_load_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(cfg, "CONFIG_FILE", tmp_path / "config.json")
    monkeypatch.setattr(cfg, "SCRIPT_FILE", tmp_path / "script.md")
    cfg.save_conf({"speed": 200, "theme": "День", "geometry": "900x500+10+10"})
    loaded = cfg.load_conf()
    assert loaded["speed"] == 200
    assert loaded["theme"] == "День"
    assert loaded["geometry"] == "900x500+10+10"
    assert (tmp_path / "config.json").exists()


def test_broken_config_does_not_break_startup(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "CONFIG_FILE", tmp_path / "config.json")
    (tmp_path / "config.json").write_text("{ битый json", encoding="utf-8")
    assert cfg.load_conf() == cfg.DEFAULTS


def test_script_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(cfg, "SCRIPT_FILE", tmp_path / "script.md")
    cfg.save_script("Привет мир\n# Раздел\nтекст")
    assert cfg.load_script() == "Привет мир\n# Раздел\nтекст"


def test_missing_script_returns_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "SCRIPT_FILE", tmp_path / "нет.md")
    assert cfg.load_script() == ""


def test_parse_sections():
    assert cfg.parse_sections("# A\nтекст\n# B\nещё") == [("A", 0), ("B", 2)]
    assert cfg.parse_sections("нет разделов") == []
    assert cfg.parse_sections("#\n# Два")[0][0] == "Раздел 1"


def test_reading_minutes():
    assert cfg.reading_minutes(" ".join(["слово"] * 125), 125) == 1.0
    assert cfg.reading_minutes("", 125) == 0.0
