import click
from click.testing import CliRunner, LaunchCall, Result

@click.command()
def cli():
    rc = click.launch("https://example.com")
    click.launch("/tmp/report.txt", locate=True)
    click.launch("https://example.com", True)
    click.echo(f"rc={rc}")

result = CliRunner().invoke(cli)
print(result.output, end="")
for call in result.launches:
    print(call)
print(result.launches[1] == ("/tmp/report.txt", False, True))

@click.command()
def quiet():
    click.echo("hi")

@click.command()
def failing():
    click.launch("a.html", wait=True)
    raise click.UsageError("nope")

runner = CliRunner()
print(runner.invoke(quiet).launches)
r = runner.invoke(failing)
print(r.exit_code, r.launches)
print(Result(CliRunner(), b"", b"", b"", None, 0, None).launches)
print(repr(LaunchCall("x")), LaunchCall("x") == ("x", False, False), hasattr(click, "LaunchCall"))
