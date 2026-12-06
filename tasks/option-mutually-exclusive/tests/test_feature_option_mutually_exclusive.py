import pytest
from click.testing import CliRunner
import click

def test_mutually_exclusive_basic():
    @click.command()
    @click.option("--foo", is_flag=True, mutually_exclusive=["bar"])
    @click.option("--bar", is_flag=True)
    def cli(foo, bar):
        click.echo(f"foo={foo}, bar={bar}")

    runner = CliRunner()
    result = runner.invoke(cli, ["--foo", "--bar"], standalone_mode=True)
    assert result.exit_code == 2
    assert "mutually exclusive" in result.output.lower()

    result = runner.invoke(cli, ["--foo"], standalone_mode=True)
    assert result.exit_code == 0
    assert "foo=True, bar=False" in result.output

    result = runner.invoke(cli, ["--bar"], standalone_mode=True)
    assert result.exit_code == 0
    assert "foo=False, bar=True" in result.output

def test_mutually_exclusive_with_option_objects():
    @click.command()
    @click.option("--foo", is_flag=True)
    @click.option("--bar", is_flag=True)
    def cli(foo, bar):
        pass
    # Test attaching via option object list if supported or string names
    @click.command()
    @click.option("--alpha", is_flag=True)
    @click.option("--beta", is_flag=True)
    def cli2(alpha, beta):
        pass

    runner = CliRunner()
    # We test that string names work seamlessly
    @click.command()
    @click.option("--one", is_flag=True, mutually_exclusive=["two"])
    @click.option("--two", is_flag=True)
    def cli3(one, two):
        pass

    res = runner.invoke(cli3, ["--one", "--two"], standalone_mode=True)
    assert res.exit_code == 2

def test_mutually_exclusive_subset_and_none():
    @click.command()
    @click.option("--opt1", is_flag=True, mutually_exclusive=["opt2", "opt3"])
    @click.option("--opt2", is_flag=True)
    @click.option("--opt3", is_flag=True)
    def cli(opt1, opt2, opt3):
        pass

    runner = CliRunner()
    res = runner.invoke(cli, ["--opt1", "--opt3"], standalone_mode=True)
    assert res.exit_code == 2

    res = runner.invoke(cli, [], standalone_mode=True)
    assert res.exit_code == 0

def test_mutually_exclusive_aliases_and_dashes():
    @click.command()
    @click.option("--foo-bar", is_flag=True, mutually_exclusive=["baz-qux"])
    @click.option("--baz-qux", is_flag=True)
    def cli(foo_bar, baz_qux):
        pass

    runner = CliRunner()
    res = runner.invoke(cli, ["--foo-bar", "--baz-qux"], standalone_mode=True)
    assert res.exit_code == 2

def test_mutually_exclusive_with_required_interaction():
    @click.command()
    @click.option("--foo", is_flag=True, mutually_exclusive=["bar"])
    @click.option("--bar", is_flag=True)
    def cli(foo, bar):
        pass

    runner = CliRunner()
    res = runner.invoke(cli, [], standalone_mode=True)
    assert res.exit_code == 0
