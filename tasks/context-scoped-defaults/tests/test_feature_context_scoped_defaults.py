import click
from click.testing import CliRunner


def test_context_scoped_default_basic():
    @click.command()
    @click.option("--count", default=1, type=int)
    @click.pass_context
    def cli(ctx, count):
        click.echo(f"count: {count}")

    @click.group()
    @click.pass_context
    def main(ctx):
        ctx.set_default("count", 42)

    main.add_command(cli)

    runner = CliRunner()
    result = runner.invoke(main, ["cli"])
    assert result.exit_code == 0
    assert "count: 42" in result.output


def test_context_scoped_default_override_by_cli():
    @click.command()
    @click.option("--count", default=1, type=int)
    @click.pass_context
    def cli(ctx, count):
        click.echo(f"count: {count}")

    @click.group()
    @click.pass_context
    def main(ctx):
        ctx.set_default("count", 42)

    main.add_command(cli)

    runner = CliRunner()
    result = runner.invoke(main, ["cli", "--count", "10"])
    assert result.exit_code == 0
    assert "count: 10" in result.output


def test_context_scoped_default_nested_inheritance():
    @click.command()
    @click.option("--name", default="world")
    def sub(name):
        click.echo(f"hello {name}")

    @click.group()
    @click.pass_context
    def group2(ctx):
        ctx.set_default("name", "nested")

    @click.group()
    @click.pass_context
    def group1(ctx):
        ctx.set_default("name", "parent")

    group1.add_command(group2)
    group2.add_command(sub)

    runner = CliRunner()
    result = runner.invoke(group1, ["group2", "sub"])
    assert result.exit_code == 0
    assert "hello nested" in result.output


def test_context_scoped_default_callable():
    @click.command()
    @click.option("--val", default="static")
    def cli(val):
        click.echo(f"val: {val}")

    @click.group()
    @click.pass_context
    def main(ctx):
        ctx.set_default("val", lambda: "dynamic")

    main.add_command(cli)

    runner = CliRunner()
    result = runner.invoke(main, ["cli"])
    assert result.exit_code == 0
    assert "val: dynamic" in result.output


def test_context_scoped_default_precedence_over_default_map():
    @click.command()
    @click.option("--port", default=80, type=int)
    def cli(port):
        click.echo(f"port: {port}")

    @click.group(context_settings={"default_map": {"cli": {"port": 8080}}})
    @click.pass_context
    def main(ctx):
        ctx.set_default("port", 5000)

    main.add_command(cli)

    runner = CliRunner()
    result = runner.invoke(main, ["cli"])
    assert result.exit_code == 0
    assert "port: 5000" in result.output


def test_context_scoped_default_type_casting():
    @click.command()
    @click.option("--num", type=int)
    def cli(num):
        click.echo(f"num type: {type(num).__name__}, val: {num}")

    @click.group()
    @click.pass_context
    def main(ctx):
        ctx.set_default("num", "123")

    main.add_command(cli)

    runner = CliRunner()
    result = runner.invoke(main, ["cli"])
    assert result.exit_code == 0
    assert "num type: int, val: 123" in result.output
