"""Build and smoke-test the installed wheel away from the source checkout."""

import os
import subprocess
import sys
import tempfile
import venv
from pathlib import Path


def run(command, directory):
    subprocess.run(command, cwd=directory, check=True)


def check():
    source = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        wheels = root / "wheels"
        run([sys.executable, "-m", "build", "--wheel", "--outdir", str(wheels)], source)
        environment = root / "environment"
        venv.EnvBuilder(with_pip=True).create(environment)
        binary = environment / ("Scripts" if os.name == "nt" else "bin")
        python = binary / ("python.exe" if os.name == "nt" else "python")
        run(
            [
                str(python),
                "-m",
                "pip",
                "install",
                "-c",
                str(source / "requirements-publishing.txt"),
                str(next(wheels.glob("*.whl"))),
            ],
            root,
        )
        probe = root / "probe.py"
        probe.write_text(
            """from pathlib import Path
import jvh
from jvh.cli import main
from importlib.resources import files
assert 'environment' in str(jvh.__file__)
for asset in ['site.html', 'site-search.js', 'print.js']:
    assert files('jvh').joinpath('assets', asset).is_file()
Path('schema.yaml').write_text('title: Installed wheel\\ntype: integer\\nexamples: [1, not-an-integer]\\n')
assert main(['doc', 'schema.yaml', '--site', '--check-examples', '-o', 'public']) == 0
assert main(['check-links', 'public']) == 0
assert main(['doc', 'schema.yaml', '--format', 'markdown', '-o', 'schema.md']) == 0
""",
            encoding="utf-8",
        )
        run([str(python), str(probe)], root)
    print("PUBLISHING_WHEEL_OK")


if __name__ == "__main__":
    check()
