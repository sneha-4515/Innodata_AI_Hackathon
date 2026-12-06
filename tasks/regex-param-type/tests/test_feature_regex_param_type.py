from __future__ import annotations
import re
import pytest
import click
from click.testing import CliRunner
from click.types import RegexParamType

def test_regex_param_type_valid_match() -> None:
    @click.command()
    @click.option("--code", type=RegexParamType(r"^[A-Z]{3}-\d{4}$"))
    def cli(code: str) -> None:
        click.echo(f"CODE: {code}")

    runner = CliRunner()
    result = runner.invoke(cli, ["--code", "ABC-1234"])
    assert result.exit_code == 0
    assert result.output.strip() == "CODE: ABC-1234"

def test_regex_param_type_invalid_match() -> None:
    @click.command()
    @click.option("--code", type=RegexParamType(r"^[A-Z]{3}-\d{4}$"))
    def cli(code: str) -> None:
        click.echo(f"CODE: {code}")

    runner = CliRunner()
    result = runner.invoke(cli, ["--code", "abc-1234"], standalone_mode=False)
    assert isinstance(result.exception, click.BadParameter)
    assert "does not match the regular expression" in str(result.exception)

def test_regex_param_type_flags() -> None:
    @click.command()
    @click.option("--code", type=RegexParamType(r"^[a-z]+$", flags=re.IGNORECASE))
    def cli(code: str) -> None:
        click.echo(f"CODE: {code}")

    runner = CliRunner()
    result = runner.invoke(cli, ["--code", "ABC"])
    assert result.exit_code == 0
    assert result.output.strip() == "CODE: ABC"

def test_regex_param_type_compiled_pattern() -> None:
    pat = re.compile(r"^\d+$")
    param_type = RegexParamType(pat)
    assert param_type.pattern == r"^\d+$"

    with pytest.raises(ValueError, match="Cannot specify flags when passing a compiled pattern."):
        RegexParamType(pat, flags=re.IGNORECASE)

def test_regex_param_type_invalid_pattern() -> None:
    with pytest.raises(ValueError, match="Invalid regular expression pattern:"):
        RegexParamType(r"[unclosed")

def test_regex_param_type_repr() -> None:
    pt = RegexParamType(r"foo.*bar")
    assert repr(pt) == "RegexParamType('foo.*bar')"

def test_regex_param_type_argument() -> None:
    @click.command()
    @click.argument("val", type=RegexParamType(r"^yes|no$"))
    def cli(val: str) -> None:
        click.echo(val)

    runner = CliRunner()
    res_ok = runner.invoke(cli, ["yes"])
    assert res_ok.exit_code == 0
    assert res_ok.output.strip() == "yes"

    res_fail = runner.invoke(cli, ["maybe"], standalone_mode=False)
    assert isinstance(res_fail.exception, click.BadParameter)
