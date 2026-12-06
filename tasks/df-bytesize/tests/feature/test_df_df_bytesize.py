"""DEVFACTORY feature tests for task df-bytesize (golden task).

Criterion traceability: every test name starts with ``test_ac<N>_`` and verifies AC-<N>.
"""

import pytest

import click
from click.testing import CliRunner


def _cli(param_type):
    @click.command()
    @click.option("--size", type=param_type)
    def cli(size):
        click.echo(repr(size))

    return cli


def _run(param_type, value):
    return CliRunner().invoke(_cli(param_type), ["--size", value])


# AC-1: exported ParamType, plain integers mean bytes ------------------------------
def test_ac1_exported_param_type():
    assert isinstance(click.ByteSize(), click.ParamType)
    assert click.ByteSize.name == "bytesize"
    assert repr(click.ByteSize()) == "ByteSize"


@pytest.mark.parametrize(("value", "expected"), [("0", 0), ("512", 512), ("  42 ", 42), ("7B", 7)])
def test_ac1_plain_bytes(value, expected):
    result = _run(click.ByteSize(), value)
    assert result.exit_code == 0, result.output
    assert result.output.strip() == repr(expected)


# AC-2: decimal units are powers of 1000, case-insensitive ---------------------------
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1K", 1000),
        ("1kb", 1000),
        ("2M", 2_000_000),
        ("3MB", 3_000_000),
        ("1g", 1_000_000_000),
        ("2TB", 2_000_000_000_000),
        ("1.5K", 1500),
        ("10 MB", 10_000_000),
    ],
)
def test_ac2_decimal_units(value, expected):
    assert click.ByteSize().convert(value, None, None) == expected


# AC-3: binary units are powers of 1024 --------------------------------------------
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1KiB", 1024),
        ("4 kib", 4096),
        ("1MiB", 1024**2),
        ("2GiB", 2 * 1024**3),
        ("1TiB", 1024**4),
        ("0.5KiB", 512),
    ],
)
def test_ac3_binary_units(value, expected):
    assert click.ByteSize().convert(value, None, None) == expected


# AC-4: invalid input is rejected with a usage error --------------------------------
@pytest.mark.parametrize("value", ["", "abc", "-1", "1.5B", "0.0001K", "1XB", "1.K", "KB", "1 2"])
def test_ac4_invalid_values(value):
    result = _run(click.ByteSize(), value)
    assert result.exit_code == 2
    assert "is not a valid byte size" in result.output


def test_ac4_bad_parameter_raised_directly():
    with pytest.raises(click.BadParameter, match="is not a valid byte size"):
        click.ByteSize().convert("ten", None, None)


# AC-5: inclusive min/max bounds -----------------------------------------------------
def test_ac5_bounds_inclusive():
    t = click.ByteSize(min=1000, max=2000)
    assert t.convert("1K", None, None) == 1000
    assert t.convert("2000", None, None) == 2000


def test_ac5_below_minimum():
    result = _run(click.ByteSize(min=1024), "1K")
    assert result.exit_code == 2
    assert "smaller than the minimum of 1024 bytes" in result.output


def test_ac5_above_maximum():
    result = _run(click.ByteSize(max=1024**2), "1.5MiB")
    assert result.exit_code == 2
    assert "larger than the maximum of 1048576 bytes" in result.output


# AC-6: integer pass-through and info dict ------------------------------------------
def test_ac6_int_passthrough_default():
    @click.command()
    @click.option("--size", type=click.ByteSize(), default=4096)
    def cli(size):
        click.echo(repr(size))

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output.strip() == "4096"


def test_ac6_negative_int_rejected():
    with pytest.raises(click.BadParameter):
        click.ByteSize().convert(-5, None, None)


def test_ac6_info_dict():
    info = click.ByteSize(min=1, max=10).to_info_dict()
    assert info["param_type"] == "ByteSize"
    assert info["name"] == "bytesize"
    assert info["min"] == 1
    assert info["max"] == 10
