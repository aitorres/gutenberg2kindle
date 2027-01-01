"""Unit tests for the auxiliary module that handles configuration values"""

from io import StringIO
from pathlib import Path
from typing import Union

import pytest

from gutenberg2kindle import config


def test_get_config(tmp_path: Path) -> None:
    """Existing settings files may predate the attachment size limit."""
    (tmp_path / "settings.cfg").write_text(
        "[settings]\nsmtp_port = 587\nsmtp_server = mail.example.org\n",
        encoding="utf-8",
    )
    config.setup_settings()

    with pytest.raises(ValueError, match="`pokemon` is not a valid setting name"):
        config.get_config("pokemon")

    assert config.get_config(config.SETTINGS_SMTP_PORT) == 587
    assert config.get_config(config.SETTINGS_SMTP_SERVER) == "mail.example.org"
    assert config.get_config(config.SETTINGS_SIZE_LIMIT_IN_MB) == 15

    assert config.get_config() == {
        config.SETTINGS_SMTP_PORT: 587,
        config.SETTINGS_SMTP_SERVER: "mail.example.org",
        config.SETTINGS_SENDER_EMAIL: "",
        config.SETTINGS_KINDLE_EMAIL: "",
        config.SETTINGS_FORMAT: config.FORMAT_AUTO,
        config.SETTINGS_SIZE_LIMIT_IN_MB: config.DEFAULT_MAX_SIZE_IN_MB,
    }


def test_set_config() -> None:
    """Unit tests for the function that stores a config variable"""
    config.setup_settings()

    with pytest.raises(ValueError, match="`pokemon` is not a valid setting name"):
        config.set_config("pokemon", 151)

    with pytest.raises(ValueError, match="`pokemon` is not a valid format"):
        config.set_config(config.SETTINGS_FORMAT, "pokemon")

    assert config.get_config(config.SETTINGS_SMTP_SERVER) == ""
    config.set_config(config.SETTINGS_SMTP_SERVER, "mail.example.org")
    config.set_config(config.SETTINGS_SIZE_LIMIT_IN_MB, "12")
    assert config.get_config(config.SETTINGS_SIZE_LIMIT_IN_MB) == 12

    config.settings.clear()
    config.setup_settings()
    assert config.get_config(config.SETTINGS_SMTP_SERVER) == "mail.example.org"
    assert config.get_config(config.SETTINGS_SIZE_LIMIT_IN_MB) == 12


def test_setup_settings() -> None:
    """Unit tests for the function that boots up settings"""
    for setting in config.AVAILABLE_SETTINGS:
        assert setting not in config.settings

    config.setup_settings()

    for setting in config.AVAILABLE_SETTINGS:
        assert setting in config.settings


def test_interactive_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit tests for the interactive config funcionality"""
    config.setup_settings()
    default_settings: dict[str, Union[str, int]] = config.settings.copy()

    # all blank
    monkeypatch.setattr("sys.stdin", StringIO("\n" * len(config.AVAILABLE_SETTINGS)))
    config.interactive_config()
    new_settings_1 = config.get_config()
    assert default_settings == new_settings_1

    # changing values
    monkeypatch.setattr(
        "sys.stdin",
        StringIO(
            "localhost\n8080\nexample@example.org\nkindle@example.org\nno_images\n7\n"
        ),
    )
    config.interactive_config()
    new_settings_2 = config.get_config()
    assert default_settings != new_settings_2
    assert new_settings_2 == {
        "smtp_server": "localhost",
        "smtp_port": 8080,
        "sender_email": "example@example.org",
        "kindle_email": "kindle@example.org",
        "format": "no_images",
        "size_limit_in_mb": 7,
    }
