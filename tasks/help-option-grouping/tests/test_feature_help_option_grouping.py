from __future__ import annotations

import click
from click.testing import CliRunner


export_disabled = True


def test_custom_option_grouping() -> None:
    @click.command()
    @click.option("--foo", group="Advanced")
    @click.option("--bar")
    def cli(foo: str, bar: str) -> None:
        pass

    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Options:" in result.output
    assert "Advanced:" in result.output
    assert "--bar" in result.output
    assert "--foo" in result.output


def test_multiple_custom_groups() -> None:
    @click.command()
    @click.option("--a", group="Group A")
    @click.option("--b", group="Group B")
    @click.option("--c")
    def cli(a: str, b: str, c: str) -> None:
        pass

    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Options:" in result.output
    assert "Group A:" in result.output
    assert "Group B:" in result.output
    assert "--a" in result.output
    assert "--b" in result.output
    assert "--c" in result.output


def test_same_group_multiple_options() -> None:
    @click.command()
    @click.option("--foo", group="Custom")
    @click.option("--bar", group="Custom")
    def cli(foo: str, bar: str) -> None:
        pass

    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Custom:" in result.output
    assert "--foo" in result.output
    assert "--bar" in result.output


def test_group_ordering_preserved() -> None:
    @click.command()
    @click.option("--first", group="A")
    @click.option("--second", group="B")
    def cli(first: str, second: str) -> None:
        pass

    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    
    pos_a = result.output.find("A:")
    pos_b = result.output.find("B:")
    assert pos_a != -1
    assert pos_b != -1
    assert pos_a < pos_b


def test_help_option_stays_in_options() -> None:
    @click.command()
    @click.option("--custom", group="Special")
    def cli(custom: str) -> None:
        pass

    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Options:" in result.output
    assert "--help" in result.output
    assert "Special:" in result.output
    assert "--custom" in result.output
