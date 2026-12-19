import json, os, subprocess, sys, tempfile
import click
from click.testing import CliRunner
R = {}
def _rec(label, res):
    exc = res.exception
    R[label] = [res.exit_code, res.output,
                None if exc is None or isinstance(exc, SystemExit) else type(exc).__name__ + ': ' + str(exc)]
import shutil
d = '/tmp/crucible-demo'  # fixed path: tracebacks must not differ between runs
shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
for fn, src in {'demo.py': 'import click\n\n\n@click.group(prefix_matching=True)\ndef cli():\n    """Service control."""\n\n\n@cli.command()\ndef start():\n    click.echo("starting")\n\n\n@cli.command()\ndef status():\n    click.echo("all good")\n\n\n@cli.command()\ndef stop():\n    click.echo("stopping")\n\n\nif __name__ == "__main__":\n    cli()\n'}.items():
    p = os.path.join(d, fn); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w').write(src)
for cmd in [['python', 'demo.py', 'star'], ['python', 'demo.py', 'stat'], ['python', 'demo.py', 'st']]:
    argv = [sys.executable if a == 'python' else a for a in cmd]
    try:
        p = subprocess.run(argv, cwd=d, capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, NO_COLOR='1'))
        R['demo: ' + ' '.join(cmd)] = [p.returncode, p.stdout, p.stderr[-800:]]
    except subprocess.TimeoutExpired:
        R['demo: ' + ' '.join(cmd)] = ['timeout']
import re  # object addresses differ between runs
print(re.sub(r'0x[0-9a-fA-F]{6,}', '0x?', json.dumps(R, sort_keys=True)))
