"""Готовность к портативной сборке: пути рядом с exe."""
import sys

import config as cfg
import paths


def test_app_dir_normal_mode():
    assert (paths.HERE / "main.py").exists()
    assert (paths.HERE / "model").exists()


def test_app_dir_frozen_points_to_exe_folder(monkeypatch, tmp_path):
    fake_exe = tmp_path / "Sufler.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe), raising=False)
    assert paths.app_dir() == tmp_path


def test_frozen_config_dir_is_data_next_to_exe(monkeypatch, tmp_path):
    fake_exe = tmp_path / "Sufler.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe), raising=False)
    assert cfg.config_dir() == tmp_path / "data"


def test_build_script_exists():
    assert (paths.HERE / "build_portable.py").exists()
    assert (paths.HERE / "PORTABLE.md").exists()
