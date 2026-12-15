"""Behavior tests for the one module that reads APP_* environment variables."""

from pathlib import Path

import pytest

from qnx_servort.errors import ValidationError
from qnx_servort.settings import load_settings


@pytest.fixture(autouse=True)
def _isolated_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Run in an empty directory with no APP_* variables so no stray .env leaks in."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("APP_LOG_LEVEL", raising=False)
    monkeypatch.delenv("APP_NATIVE_BIN_PATH", raising=False)


def test_defaults_are_info_and_autodetect() -> None:
    settings = load_settings()

    assert settings.log_level == "INFO"
    assert settings.native_bin_path is None


def test_log_level_is_accepted_case_insensitively_and_normalised(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_LOG_LEVEL", "debug")

    assert load_settings().log_level == "DEBUG"


def test_empty_native_bin_path_is_unset_not_a_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # `.env.example` ships `APP_NATIVE_BIN_PATH=`; empty must mean autodetect.
    monkeypatch.setenv("APP_NATIVE_BIN_PATH", "")

    assert load_settings().native_bin_path is None

    monkeypatch.setenv("APP_NATIVE_BIN_PATH", "   ")
    assert load_settings().native_bin_path is None

    monkeypatch.setenv("APP_NATIVE_BIN_PATH", "build/host_sim_cli.exe")
    assert load_settings().native_bin_path == "build/host_sim_cli.exe"


def test_unknown_log_level_raises_validation_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_LOG_LEVEL", "chatty")

    with pytest.raises(ValidationError, match="APP_LOG_LEVEL must be one of"):
        load_settings()
