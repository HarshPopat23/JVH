import base64
import gzip
import json
import re
import sys
from decimal import Decimal

import pytest

from jvh import Options, build_document, deepjson, discovery, render_html, trace
from jvh.cli import main, write_page
from jvh.explorer import graph_data, payload


def unpack(html, key):
    encoded = re.search(rf'id="{key}" type="application/octet-stream">([^<]+)', html)[1]
    return gzip.decompress(base64.b64decode(encoded, validate=True)).decode()


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "true false",
        "NaN",
        "Infinity",
        "1e",
        "01",
        "-.1",
        "1.",
        "[",
        "[1,]",
        "[1 2]",
        "{,}",
        '{"x":}',
        '{"x":1,}',
        '{"x" 0}',
        r'{"a":1,"\u0061":2}',
        r'"\ud800"',
        r'{"\udfff": true}',
        '"\n"',
        '"bad',
    ],
)
def test_strict_json_at_any_depth(bad):
    with pytest.raises(ValueError):
        deepjson.loads("[" * 1200 + bad + "]" * 1200 if bad else bad)


def test_exact_json():
    raw = r' {"x/y~": [true,false,null,{},[],0,-0,1.23333333333333333333,1e800,"\ud83d\ude80"]}'
    expected = json.loads(raw, parse_float=Decimal)
    assert deepjson.loads(raw) == expected
    assert json.loads(deepjson.dumps(expected), parse_float=Decimal) == expected


def test_deep_cli_and_last_chapter(tmp_path):
    schema = tmp_path / "schema.json"
    instance = tmp_path / "data.json"
    output = tmp_path / "report.html"
    depth = 1100
    limit = sys.getrecursionlimit()
    schema.write_text('{"items":\n' * depth + '{"type":"integer"}' + "}" * depth)
    instance.write_text("[" * depth + '"secret"' + "]" * depth)
    args = [
        "doc",
        str(schema),
        "--instance",
        str(instance),
        "--strict",
        "-o",
        str(output),
    ]
    assert main(args) == 2
    assert not output.exists()
    assert main([*args, "--unlimited"]) == 1
    assert sys.getrecursionlimit() == limit
    page = output.read_text(encoding="utf-8")
    data = json.loads(unpack(page, "data"))
    assert "secret" not in str(data)
    last = data["nodes"][-1]
    assert last["pointer"] == "/items" * depth
    assert last["lines"] == [depth + 1, depth + 1]
    step = data["trace"]["steps"][-1]
    assert step["failure"] == "type"
    assert step["pointer"] == "/0" * depth
    assert step["parent"] == depth - 1
    assert last["id"] in unpack(page, f"cards-{depth // 256}")
    assert unpack(page, "raw-" + data["nodes"][0]["id"]) == schema.read_text().replace(
        "\n", ""
    )


def test_deep_schema_errors_and_cycles(tmp_path, make):
    instance = tmp_path / "i.json"
    instance.write_text("null")
    schema = tmp_path / "s.json"
    schema.write_text('{"not":' * 1200 + '{"required":true}' + "}" * 1200)
    with pytest.raises(ValueError, match="invalid Draft"):
        build_document(schema, options=Options(unlimited=True, instance=instance))
    with pytest.raises(ValueError, match="non-progressing"):
        make(
            {"$dynamicAnchor": "t", "$dynamicRef": "#t"},
            unlimited=True,
            instance=instance,
        )


def test_deep_annotations_and_container_comparison(tmp_path):
    schema = tmp_path / "s.json"
    instance = tmp_path / "i.json"
    value = "[" * 1400 + '{"b":true,"a":0}' + "]" * 1400
    schema.write_text('{"const":' + value + "}")
    instance.write_text(value.replace('"b":true,"a":0', '"a":0.0,"b":true'))
    options = Options(unlimited=True, instance=instance)
    assert build_document(schema, options=options).trace.valid
    instance.write_text(value.replace("true", "1"))
    assert not build_document(schema, options=options).trace.valid
    doc = build_document(schema, options=Options(unlimited=True))
    assert "&#34;b&#34;" in render_html(doc)


def test_budgets_are_per_build(make, tmp_path, monkeypatch):
    instance = tmp_path / "i.json"
    instance.write_text("[[0]]")
    schema = {"$dynamicAnchor": "item", "items": {"$dynamicRef": "#item"}}
    monkeypatch.setattr(discovery, "MAX_BINDINGS", 0)
    monkeypatch.setattr(discovery, "MAX_STATES", 0)
    monkeypatch.setattr(trace, "MAX_ACTIVE", 0)
    monkeypatch.setattr(trace, "MAX_VISITS", 0)
    monkeypatch.setattr(trace, "MAX_POINTER_CHARS", 0)
    doc = make(schema, unlimited=True, instance=instance)
    assert doc.discovery.complete and doc.discovery.selections == 1
    assert doc.trace.valid and len(doc.trace.steps) == 5
    assert json.loads("".join(payload(graph_data(doc, stream=True)))) == json.loads(
        json.dumps(graph_data(doc))
    )
    assert not make(schema, auto_contexts=True).discovery.complete


def test_large_numbers_and_safe_html(tmp_path):
    schema = tmp_path / "s.json"
    instance = tmp_path / "i.json"
    number = "7" * 5000
    schema.write_text(
        '{"description":"</script><script>alert(42)</script>","multipleOf":'
        + number
        + "}"
    )
    instance.write_text(number)
    doc = build_document(schema, options=Options(instance=instance, unlimited=True))
    assert doc.trace.valid
    page = render_html(doc)
    assert "alert(42)" not in page
    assert "<script>alert(42)" not in unpack(page, "cards-0")
    assert number in unpack(page, "raw-" + doc.nodes[0].id)


def test_incomplete_stream_does_not_replace_report(tmp_path):
    path = tmp_path / "report.html"
    path.write_text("keep")

    def interrupted():
        yield "partial"
        raise ValueError("failed to render")

    with pytest.raises(ValueError, match="failed to render"):
        write_page(path, interrupted(), [])
    assert path.read_text() == "keep"
    assert list(tmp_path.iterdir()) == [path]


def test_dynamic_reentry_for_each_nested_array(tmp_path, make):
    instance = tmp_path / "instance.json"
    depth = 1500
    instance.write_text("[" * depth + "42" + "]" * depth)
    schema = {
        "$id": "https://example.com/outer",
        "$dynamicAnchor": "element",
        "$ref": "base",
        "$defs": {
            "base": {
                "$id": "base",
                "$dynamicAnchor": "element",
                "items": {"$dynamicRef": "#element"},
            }
        },
    }
    doc = make(schema, instance=instance, unlimited=True)
    assert doc.discovery.complete and doc.discovery.selections == 1
    assert doc.trace.valid
    visits = [step for step in doc.trace.steps if step.via == "$dynamicRef"]
    assert len(visits) == depth
    assert all(step.node is doc.roots[0] for step in visits)
    assert visits[-1].pointer == "/0" * depth


def test_unlimited_registration_and_manual_contexts(tmp_path):
    source = tmp_path / "schema.json"
    source.write_text(
        '{"$id":"urn:entry","$dynamicAnchor":"item","$dynamicRef":"#item"}'
    )
    contexts = tmp_path / "paths.json"
    case = {
        "label": "root",
        "entry": "urn:entry",
        "steps": [],
        "target": "urn:entry#/$dynamicRef",
    }
    contexts.write_text(json.dumps([case] * 65))
    aliases = [(f"urn:alias:{i}", source) for i in range(1025)]
    options = Options(register=aliases, contexts=contexts, unlimited=True)
    doc = build_document(source, options=options)
    assert not doc.diagnostics
    assert len(doc.roots[0].contexts) == 65
    assert all(c.selected is doc.roots[0] for c in doc.roots[0].contexts)
