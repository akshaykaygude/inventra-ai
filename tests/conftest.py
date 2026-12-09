"""Shared fixtures for application tests."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from inventra_ai.core.config import get_settings


@pytest.fixture
def isolated_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Path]:
    """Use a fresh settings cache and a directory without a local .env file."""
    monkeypatch.chdir(tmp_path)
    for name in tuple(os.environ):
        if name.upper().startswith("INVENTRA_"):
            monkeypatch.delenv(name)

    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()
