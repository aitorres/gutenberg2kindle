"""Keep CLI and configuration tests independent of the user's settings."""

from pathlib import Path

import pytest
import usersettings

from gutenberg2kindle import config


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the real settings backend with a fresh file for each test."""
    settings = usersettings.Settings("gutenberg2kindle")
    settings.settings_directory = str(tmp_path)
    settings.settings_file = str(tmp_path / "settings.cfg")
    monkeypatch.setattr(config, "settings", settings)
