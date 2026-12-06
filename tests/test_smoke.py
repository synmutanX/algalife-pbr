"""Smoke tests: the package imports, has a version, and its CLI answers --help."""

import pytest

import pbr
from pbr.__main__ import main


def test_package_has_version() -> None:
    assert pbr.__version__


def test_cli_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0
    assert "usage: pbr" in capsys.readouterr().out


def test_cli_without_arguments_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "usage: pbr" in capsys.readouterr().out