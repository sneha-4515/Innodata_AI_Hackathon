import pytest
import click
from click.testing import CliRunner


def test_pre_invoke_basic():
    called = []

    @click.command()
    @click.option("--name", default="World")
    @click.pass_context
    def cli(ctx, name):
        called.append(("callback", name))
        return "ok"

    cli.pre_invoke = lambda ctx: called.append(("pre", ctx.params.get("name")))

    runner = CliRunner()
    result = runner.invoke(cli, ["--name", "Click"], standalone_mode=False)
    assert result.exit_code == 0
    assert called == [("pre", "Click"), ("callback", "Click")]
    assert result.return_value == "ok"


def test_post_invoke_basic():
    called = []

    @click.command()
    @click.option("--val", default="123")
    def cli(val):
        called.append(("callback", val))
        return 42

    cli.post_invoke = lambda ctx: called.append(("post", ctx.params.get("val")))

    runner = CliRunner()
    result = runner.invoke(cli, ["--val", "999"], standalone_mode=False)
    assert result.exit_code == 0
    assert called == [("callback", "999"), ("post", "999")]
    assert result.return_value == 42


def test_multiple_pre_and_post_hooks():
    order = []

    def hook1(ctx):
        order.append("pre1")

    def hook2(ctx):
        order.append("pre2")

    def post1(ctx):
        order.append("post1")

    def post2(ctx):
        order.append("post2")

    @click.command(
        pre_invoke=[hook1, hook2],
        post_invoke=[post1, post2]
    )
    def cli():
        order.append("main")

    runner = CliRunner()
    result = runner.invoke(cli, [], standalone_mode=False)
    assert result.exit_code == 0
    assert order == ["pre1", "pre2", "main", "post1", "post2"]


def test_pre_invoke_modifies_params():
    @click.command()
    @click.option("--count", default=1)
    @click.pass_context
    def cli(ctx, count):
        return count * 10

    def modify_params(ctx):
        ctx.params["count"] = 5

    cli.pre_invoke = modify_params

    runner = CliRunner()
    result = runner.invoke(cli, ["--count", "2"], standalone_mode=False)
    assert result.exit_code == 0
    assert result.return_value == 50


def test_pre_invoke_abort_stops_execution():
    called = []

    def failing_pre(ctx):
        called.append("pre")
        raise click.Abort()

    @click.command(pre_invoke=failing_pre)
    def cli():
        called.append("main")

    runner = CliRunner()
    result = runner.invoke(cli, [], standalone_mode=True)
    assert result.exit_code != 0
    assert called == ["pre"]


def test_post_invoke_not_run_on_exception():
    called = []

    @click.command(
        post_invoke=lambda ctx: called.append("post")
    )
    def cli():
        called.append("main")
        raise ValueError("fail")

    runner = CliRunner()
    result = runner.invoke(cli, [], standalone_mode=False)
    assert isinstance(result.exception, ValueError)
    assert called == ["main"]
