import json, os, subprocess, sys, tempfile
import click
from click.testing import CliRunner
R = {}
def _rec(label, res):
    exc = res.exception
    R[label] = [res.exit_code, res.output,
                None if exc is None or isinstance(exc, SystemExit) else type(exc).__name__ + ': ' + str(exc)]
def _make_requires_excludes_abc():
    import click

    @click.command()
    @click.option("--a", requires=["b"], excludes=["c"])
    @click.option("--b")
    @click.option("--c", excludes=["b"])
    def cli(a, b, c):
        click.echo("ok")
    return cli
for argv in [[], ['--a', '1'], ['--b', '2'], ['--c', '3'], ['--a', '1', '--b', '2'], ['--b', '2', '--a', '1'], ['--a', '1', '--c', '3'], ['--c', '3', '--a', '1'], ['--b', '2', '--c', '3'], ['--c', '3', '--b', '2'], ['--a', '1', '--b', '2', '--c', '3'], ['--a', '1', '--c', '3', '--b', '2'], ['--b', '2', '--a', '1', '--c', '3'], ['--b', '2', '--c', '3', '--a', '1'], ['--c', '3', '--a', '1', '--b', '2'], ['--c', '3', '--b', '2', '--a', '1']]:
    try:
        _rec('requires_excludes_abc' + ': ' + ' '.join(argv), CliRunner().invoke(_make_requires_excludes_abc(), argv))
    except Exception as e:
        R['requires_excludes_abc' + ': ' + ' '.join(argv)] = ['raised', type(e).__name__, str(e)]
import shutil
d = '/tmp/crucible-demo'  # fixed path: tracebacks must not differ between runs
shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
for fn, src in {'demo.py': 'import click\n\n\n@click.command()\n@click.option("--user", envvar="DEMO_USER", default="admin")\n@click.option("--password", requires=["user"])\n@click.option("--token", excludes="password")\ndef cli(user, password, token):\n    click.echo("ok")\n\n\nif __name__ == "__main__":\n    cli()\n'}.items():
    p = os.path.join(d, fn); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w').write(src)
for cmd in [['python', 'demo.py', '--password', 'x'], ['python', 'demo.py', '--user', 'bob', '--password', 'x'], ['python', 'demo.py', '--user', 'bob', '--token', 't', '--password', 'x']]:
    argv = [sys.executable if a == 'python' else a for a in cmd]
    try:
        p = subprocess.run(argv, cwd=d, capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, NO_COLOR='1'))
        R['demo: ' + ' '.join(cmd)] = [p.returncode, p.stdout, p.stderr[-800:]]
    except subprocess.TimeoutExpired:
        R['demo: ' + ' '.join(cmd)] = ['timeout']
import re  # object addresses differ between runs
print(re.sub(r'0x[0-9a-fA-F]{6,}', '0x?', json.dumps(R, sort_keys=True)))
