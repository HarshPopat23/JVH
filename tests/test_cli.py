import json
import subprocess
import sys
from pathlib import Path

import pytest

from jvh import build_document, render_html
from jvh.cli import main
from jvh.inputs import MAX_BYTES, MAX_DEPTH, MAX_NODES, MAX_RESOURCES


@pytest.mark.parametrize(
    "data",
    [
        "{",
        '{"x":{"a":0,"a":1}}',
        '{"number":NaN}',
        '{"n":Infinity}',
        '{"n":-Infinity}',
        "null",
        "1",
        '"str"',
        "[]",
        '{"field":"\\ud800"}',
    ],
)
def test_invalid_input(tmp_path, data, capsys):
    source = tmp_path / "input"
    source.write_text(data)
    out = tmp_path / "out"
    assert main(["doc", str(source), "-o", str(out)]) == 2
    assert "jvh:" in capsys.readouterr().err
    assert not out.exists()


def test_dialect_and_strict(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    source = Path("input")
    source.write_text('{"$ref":"https://missing.test"}')
    assert main(["doc", "input"]) == 0
    out = Path("schema-doc.html")
    assert "unregistered resource" in out.read_text(encoding="utf-8")
    out.write_text("previous")
    monkeypatch.setattr("webbrowser.open", lambda *_: pytest.fail("launched"))
    assert main(["doc", "input", "--strict", "--open"]) == 3
    assert out.read_text(encoding="utf-8") == "previous"
    source.write_text('{"firstName":"Harsh"}')
    assert main(["doc", "input", "--strict"]) == 3
    assert "instance data" in capsys.readouterr().err
    assert main(["doc", "input", "--dialect", "7", "--strict"]) == 0
    assert "Draft 7 · fallback" in out.read_text(encoding="utf-8")
    source.write_text('{"x-object":{"$ref":"never"}}')
    assert main(["doc", "input", "--strict"]) == 0


@pytest.mark.parametrize("mode", ["ok", "false", "exception"])
def test_open_after_write(tmp_path, monkeypatch, capsys, mode):
    source = tmp_path / "my schema.json"
    source.write_text("{}")
    out = tmp_path / "new file.html"
    opened = []

    def launch(uri):
        assert out.is_file()
        opened.append(uri)
        if mode == "exception":
            raise OSError("missing browser")
        return mode == "ok"

    monkeypatch.setattr("webbrowser.open", launch)
    assert main(["doc", str(source), "--open", "--output", str(out)]) == 0
    assert opened == [out.as_uri()]
    stdout, stderr = capsys.readouterr()
    assert stdout.strip() == str(out)
    if mode != "ok":
        assert str(out) in stderr
        assert "warning" in stderr
    else:
        assert not stderr
    assert (
        main(["doc", str(source), "--open", "-o", str(tmp_path / "absent" / "file")])
        == 2
    )
    assert len(opened) == 1


@pytest.mark.parametrize("alias_kind", ["direct", "hard", "symlink"])
def test_overwrite_protection(tmp_path, alias_kind):
    source, other, sidecar = [tmp_path / n for n in ["src", "other", "keywords"]]
    source.write_bytes(b'{"$ref":"urn:a"}')
    other.write_bytes(b"true")
    sidecar.write_bytes(b"{}")
    original = [f.read_bytes() for f in (source, other, sidecar)]
    paths = [source, other, sidecar]
    alias = tmp_path / "alias"
    if alias_kind == "hard":
        alias.hardlink_to(source)
        paths.append(alias)
    elif alias_kind == "symlink":
        try:
            alias.symlink_to(other)
        except OSError as error:
            if getattr(error, "winerror", None) == 1314:
                pytest.skip("Windows account lacks permission to create symlinks")
            raise
        paths.append(alias)
    for path in paths:
        assert (
            main(
                [
                    "doc",
                    str(source),
                    "--register",
                    f"urn:a={other}",
                    "--keywords",
                    str(sidecar),
                    "-o",
                    str(path),
                ]
            )
            == 2
        )
    assert [f.read_bytes() for f in (source, other, sidecar)] == original
    if alias_kind == "hard":
        assert alias.samefile(source)
    elif alias_kind == "symlink":
        assert alias.is_symlink()


@pytest.mark.parametrize(
    "value,reason",
    [
        (" " * (MAX_BYTES + 1), "size limit"),
        ("[" * (MAX_DEPTH + 1) + "0" + "]" * (MAX_DEPTH + 1), "depth"),
        (
            json.dumps(
                {"$defs": {str(i): {"$id": f"urn:{i}"} for i in range(MAX_RESOURCES)}}
            ),
            "resource count",
        ),
        (json.dumps({"allOf": [True] * MAX_NODES}), "nodes"),
    ],
)
def test_bounds(tmp_path, value, reason, capsys):
    path = tmp_path / "too-large"
    path.write_text(value)
    assert main(["doc", str(path), "-o", str(tmp_path / "out")]) == 2
    assert reason in capsys.readouterr().err


def test_module_entry_and_numbers(tmp_path):
    path = tmp_path / "input file"
    path.write_text('{"x-large":1e500,"x-precise":0.12345678901234567890123}')
    result = subprocess.run(
        [sys.executable, "-m", "jvh", "doc", path.name],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    output = Path(result.stdout.strip())
    assert output.is_absolute()
    html = render_html(build_document(path))
    assert output.read_text(encoding="utf-8") == html
    assert "1E+500" in html
    assert "0.12345678901234567890123" in html
