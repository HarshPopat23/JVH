import json

import pytest

from jvh import Options, build_document
from jvh.explain import D0, D1, D2, D3, D4, D6, D7, D19, D20, LABELS
from jvh.explorer import graph_data
from jvh.render import render_html


def document(tmp_path, schema, value=None):
    source = tmp_path / "schema.json"
    source.write_text(json.dumps(schema))
    options = Options(graph=True)
    if value is not None:
        instance = tmp_path / "instance.json"
        instance.write_text(json.dumps(value))
        options = Options(instance=instance)
    return build_document(source, options=options)


@pytest.mark.parametrize("dialect", [D0, D1, D2, D3])
def test_early_docs_and_graph(tmp_path, dialect):
    schema = {
        "$schema": dialect + "#",
        "id": "https://example.test/root",
        "type": "object",
        "properties": {
            "name": {"type": "string", "optional": False, "required": True},
            "alternate": {"type": ["null", {"type": "string"}], "optional": True},
        },
        "extends": {"properties": {"tag": {"type": "string", "optional": True}}},
    }
    doc = document(tmp_path, schema)
    assert doc.roots[0].uri == "https://example.test/root"
    assert doc.roots[0].groups["properties"][0].required is True
    assert any(n.pointer == "/properties/alternate/type/1" for n in doc.nodes)
    assert any(n.pointer == "/extends" for n in doc.nodes)
    assert "text/html" not in "" and "<!doctype html>" in render_html(doc)
    plain = build_document(tmp_path / "schema.json")
    assert LABELS[dialect] in render_html(plain)
    assert len(graph_data(doc)["nodes"]) == len(doc.nodes)
    assert not doc.diagnostics


@pytest.mark.parametrize("dialect", [D0, D1, D2])
def test_early_optional_bounds_and_tuple_overflow(tmp_path, dialect):
    schema = {
        "$schema": dialect,
        "type": "object",
        "properties": {
            "count": {"type": "number", "minimum": 2, "minimumCanEqual": False},
            "tuple": {
                "optional": True,
                "type": "array",
                "items": [{"type": "integer"}],
                "additionalProperties": False,
            },
        },
    }
    assert document(tmp_path, schema, {"count": 3}).trace.valid
    assert not document(tmp_path, schema, {}).trace.valid
    assert not document(tmp_path, schema, {"count": 2}).trace.valid
    assert not document(tmp_path, schema, {"count": 3, "tuple": [1, 2]}).trace.valid


def test_draft3_required_disallow_and_type_schemas(tmp_path):
    schema = {
        "$schema": D3,
        "type": "object",
        "properties": {
            "name": {
                "required": True,
                "type": ["integer", {"type": "string", "minLength": 2}],
                "disallow": "null",
            }
        },
    }
    assert document(tmp_path, schema, {"name": "ok"}).trace.valid
    assert not document(tmp_path, schema, {"name": "x"}).trace.valid
    assert not document(tmp_path, schema, {}).trace.valid


@pytest.mark.parametrize("dialect", [D4, D6])
def test_draft4_and6_docs_graph_refs_and_trace(tmp_path, dialect):
    identifier = "id" if dialect == D4 else "$id"
    schema = {
        "$schema": dialect + "#",
        identifier: "https://example.test/root",
        "type": "object",
        "properties": {"amount": {"$ref": "#/definitions/money"}},
        "required": ["amount"],
        "definitions": {"money": {"type": "number", "minimum": 0}},
    }
    doc = document(tmp_path, schema, {"amount": 3})
    assert not doc.diagnostics
    assert doc.trace.valid
    assert any(s.node.pointer == "/definitions/money" for s in doc.trace.steps)
    assert not document(tmp_path, schema, {"amount": -1}).trace.valid
    assert doc.roots[0].uri == "https://example.test/root"


@pytest.mark.parametrize("dialect,bound", [(D4, True), (D6, 2)])
def test_bound_semantics_differ(tmp_path, dialect, bound):
    schema = {"$schema": dialect, "minimum": 2, "exclusiveMinimum": bound}
    assert not document(tmp_path, schema, 2).trace.valid
    assert document(tmp_path, schema, 3).trace.valid


def test_draft7_trace_conditional_and_tuple(tmp_path):
    schema = {
        "$schema": D7,
        "type": "array",
        "items": [{"type": "string"}, {"type": "integer"}],
        "additionalItems": False,
    }
    doc = document(tmp_path, schema, ["x", 2])
    assert doc.trace.valid
    assert [s.pointer for s in doc.trace.steps][1:] == ["/0", "/1"]
    assert not document(tmp_path, schema, ["x", 2, 3]).trace.valid


def test_recursive_2019_override(tmp_path):
    base = {
        "$schema": D19,
        "$id": "https://example.test/tree",
        "$recursiveAnchor": True,
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "children": {"type": "array", "items": {"$recursiveRef": "#"}},
        },
    }
    strict = {
        "$schema": D19,
        "$id": "https://example.test/strict",
        "$recursiveAnchor": True,
        "$ref": "https://example.test/tree",
        "unevaluatedProperties": False,
    }
    source = tmp_path / "strict.json"
    source.write_text(json.dumps(strict))
    tree = tmp_path / "tree.json"
    tree.write_text(json.dumps(base))
    inst = tmp_path / "instance.json"
    inst.write_text(json.dumps({"children": [{"typo": 1}]}))
    options = Options(
        graph=True, register=[("https://example.test/tree", tree)], instance=inst
    )
    doc = build_document(source, options=options)
    assert not doc.diagnostics
    assert not doc.trace.valid
    site = next(n for n in doc.nodes if n.refs and n.refs[0].key == "$recursiveRef")
    assert site.refs[0].initial is doc.roots[1]
    assert site.refs[0].selections[0].selected is doc.roots[0]
    assert any(
        s.via == "$recursiveRef" and s.node is doc.roots[0] for s in doc.trace.steps
    )
    inst.write_text(json.dumps({"children": [{"name": "ok"}]}))
    assert build_document(source, options=options).trace.valid


def test_2019_schema_valued_additional_properties_are_evaluated(tmp_path):
    schema = {
        "$schema": D19,
        "properties": {"foo": {"type": "string"}},
        "additionalProperties": {"type": "string"},
        "unevaluatedProperties": False,
    }
    assert document(tmp_path, schema, {"foo": "ok", "bar": "ok"}).trace.valid
    assert not document(tmp_path, schema, {"foo": "ok", "bar": 10}).trace.valid


@pytest.mark.parametrize("dialect", [D6, D7, D19])
def test_integral_decimal_is_integer(tmp_path, dialect):
    from decimal import Decimal

    source = tmp_path / "schema.json"
    source.write_text(json.dumps({"$schema": dialect, "type": "integer"}))
    instance = tmp_path / "instance.json"
    instance.write_text("1.0")
    assert build_document(source, options=Options(instance=instance)).trace.valid


def test_legacy_reference_into_explicitly_referenced_unknown_container(tmp_path):
    schema = {
        "$schema": D3,
        "type": "array",
        "items": {"$ref": "#/definitions/item"},
        "definitions": {"item": {"type": "string"}},
    }
    doc = document(tmp_path, schema, ["ok"])
    assert doc.trace.valid
    assert any(n.pointer == "/definitions/item" for n in doc.nodes)
    assert not document(tmp_path, schema, [12]).trace.valid


@pytest.mark.parametrize("dialect", [D0, D1])
def test_dot_delimited_early_reference(tmp_path, dialect):
    schema = {
        "$schema": dialect,
        "type": "object",
        "properties": {
            "name": {"type": "string", "optional": True},
            "copy": {"$ref": "#properties.name", "optional": True},
        },
    }
    doc = document(tmp_path, schema, {"copy": "ok"})
    assert not doc.diagnostics and doc.trace.valid
    assert not document(tmp_path, schema, {"copy": 2}).trace.valid


@pytest.mark.parametrize("dialect", [D0, D1])
def test_max_decimal_and_requires(tmp_path, dialect):
    schema = {
        "$schema": dialect,
        "properties": {
            "amount": {
                "type": "number",
                "maxDecimal": 2,
                "requires": "currency",
                "optional": True,
            },
            "currency": {"optional": True},
        },
    }
    assert document(tmp_path, schema, {"amount": 1.25, "currency": "USD"}).trace.valid
    assert not document(
        tmp_path, schema, {"amount": 1.251, "currency": "USD"}
    ).trace.valid
    assert not document(tmp_path, schema, {"amount": 1.25}).trace.valid


@pytest.mark.parametrize(
    "path",
    sorted(
        (
            __import__("pathlib").Path(__file__).parents[1] / "examples" / "dialects"
        ).glob("*.json")
    ),
)
def test_documented_dialect_examples(tmp_path, path):
    schema = json.loads(path.read_text())
    doc = document(tmp_path, schema, {"name": "Harsh", "score": 3})
    assert not doc.diagnostics
    assert doc.trace.valid
    assert not document(tmp_path, schema, {"score": 3}).trace.valid
    data = graph_data(doc)
    assert data["trace"]["valid"]
    assert "<!doctype html>" in render_html(doc)


def test_invalid_legacy_schema_is_clean_cli_error(tmp_path):
    from jvh.cli import main

    source = tmp_path / "schema.json"
    source.write_text(json.dumps({"$schema": D4, "required": True}))
    instance = tmp_path / "instance.json"
    instance.write_text("{}")
    assert (
        main(
            [
                "doc",
                str(source),
                "--instance",
                str(instance),
                "-o",
                str(tmp_path / "out.html"),
            ]
        )
        == 2
    )

def test_2019_bare_true_branch_does_not_evaluate_properties(tmp_path):
    schema={"$schema":D19,"allOf":[True],"unevaluatedProperties":False}
    assert document(tmp_path,schema,{}).trace.valid
    assert not document(tmp_path,schema,{"extra":1}).trace.valid

def test_recursive_2019_scope_stops_at_unmarked_resource(tmp_path):
    base={"$schema":D19,"$id":"https://e.test/base","$recursiveAnchor":True,
          "properties":{"children":{"type":"array","items":{"$recursiveRef":"#"}}}}
    middle={"$schema":D19,"$id":"https://e.test/middle","$ref":"https://e.test/base"}
    outer={"$schema":D19,"$id":"https://e.test/outer","$recursiveAnchor":True,
           "$ref":"https://e.test/middle","unevaluatedProperties":False}
    files=[]
    for name,schema in (("base",base),("middle",middle),("outer",outer)):
        path=tmp_path/(name+".json");path.write_text(json.dumps(schema))
        files.append(path)
    doc=build_document(files[2],options=Options(graph=True,register=[
        ("https://e.test/base",files[0]),("https://e.test/middle",files[1])]))
    site=next(n for n in doc.nodes if n.refs and n.refs[0].key=="$recursiveRef")
    assert not doc.diagnostics
    assert site.refs[0].selections[0].selected.uri=="https://e.test/base"
