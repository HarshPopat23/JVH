import base64
import gzip
import json
import re
from pathlib import Path

import pytest

from jvh import Options, build_document, render_html
from jvh.cli import main
from jvh.explorer import graph_data

EXAMPLES = Path(__file__).parents[1] / "examples"


def unpack(html, name):
    match = re.search(rf'<script id="{name}" [^>]*>([A-Za-z0-9+/=]+)</script>', html)
    assert match
    return gzip.decompress(base64.b64decode(match[1], validate=True)).decode()


def test_default_page_and_embedded_document_match():
    path = EXAMPLES / "tree.json"
    doc = build_document(path, options=Options(auto_contexts=True))
    assert not doc.source_text
    page = render_html(doc)
    assert 'id="gpu"' not in page
    explorer = render_html(build_document(path, options=Options(graph=True)))
    assert unpack(explorer, "book") == page
    assert "worker-src blob:" in explorer
    assert "<script src=" not in explorer


@pytest.mark.parametrize("flag", ["--graph", "--all"])
def test_discovery_and_registered_source(flag, tmp_path):
    output = tmp_path / "graph.html"
    args = [
        "doc",
        str(EXAMPLES / "strict-tree.json"),
        flag,
        "--strict",
        "--register",
        f"https://example.com/tree={EXAMPLES / 'tree.json'}",
        "-o",
        str(output),
    ]
    assert main(args) == 0
    data = json.loads(unpack(output.read_text(encoding="utf-8"), "data"))
    assert data["complete"] and data["sites"] == 1
    nodes = data["nodes"]
    site = next(n for n in nodes if n["pointer"] == "/properties/children/items")
    assert site["file"] == 1
    assert site["lines"] == [9, 9]
    (ref,) = site["refs"]
    assert ref["initial"] == data["files"][1]["root"]
    ((path, target),) = ref["choices"]
    assert target == 0
    prev, source, key, to, scope = data["routes"][path - 1]
    assert prev and source == 0 and key == "$ref" and to == ref["initial"]
    assert data["scopes"][str(scope)] == [["node", 0]]


def test_source_and_script_safety(tmp_path):
    schema = tmp_path / "input.json"
    text = r"""{

  "properties": {"\u002f~": {
    "prefixItems": [true,
    false],
    "description": "</script><script>alert(1)</script> \n { }",
    "minimum": 0.123456789012345678901
  }}
}"""
    schema.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode())
    html = render_html(build_document(schema, options=Options(graph=True)))
    assert "alert(1)" not in html
    data = json.loads(unpack(html, "data"))
    assert data["files"][0]["text"] == text.splitlines()
    root, child, first, second = data["nodes"]
    assert root["lines"] == [1, 9]
    assert child["pointer"] == "/properties/~1~0"
    assert child["lines"] == [3, 8]
    assert first["lines"] == [4, 4] and second["lines"] == [5, 5]
    assert any(rule[2] == "0.123456789012345678901" for rule in child["notes"])


def test_draft7_reference_and_unresolved_strict(tmp_path):
    schema = tmp_path / "input.json"
    schema.write_text('{"$ref":"#"}')
    doc = build_document(schema, options=Options(graph=True, dialect="7"))
    assert doc.discovery is None
    assert graph_data(doc)["nodes"][0]["refs"][0]["initial"] == 0
    schema.write_text('{"$ref":"#missing"}')
    output = tmp_path / "graph.html"
    output.write_text("keep")
    assert main(["doc", str(schema), "--graph", "--strict", "-o", str(output)]) == 3
    assert output.read_text() == "keep"


def test_trace_payload_and_documentation_verdict(tmp_path):
    data = tmp_path / "instance.json"
    data.write_text('{"children": "do not embed this value"}')
    doc = build_document(EXAMPLES / "tree.json", options=Options(instance=data))
    page = render_html(doc)
    payload = unpack(page, "data")
    book = unpack(page, "book")
    assert "do not embed this value" not in payload + book
    trace = json.loads(payload)["trace"]
    assert not trace["valid"]
    assert trace["steps"][-1]["pointer"] == "/children"
    assert trace["steps"][-1]["failure"] == "type"
    assert "instance.json is invalid" in book
