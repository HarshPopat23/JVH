import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from jvh import Options, build_document, trace
from jvh.cli import main
from jvh.explorer import graph_data


@pytest.fixture
def instance(tmp_path):
    def write(value):
        path = tmp_path / "sample.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    return write


@pytest.mark.parametrize(
    ("value", "branch"),
    [({"mode": True, "left": "ok"}, "then"), ({"mode": False, "right": "ok"}, "else")],
)
def test_trace_follows_one_conditional_arm(make, instance, value, branch):
    schema = {
        "if": {"properties": {"mode": {"const": True}}},
        "then": {"properties": {"left": {"$dynamicRef": "#t"}}},
        "else": {"properties": {"right": {"$dynamicRef": "#t"}}},
        "$defs": {"t": {"$dynamicAnchor": "t", "type": "string"}},
    }
    doc = make(schema, instance=instance(value))
    assert doc.discovery.sites == 2
    assert doc.trace.valid
    assert doc.trace.steps[0].decisions == ["if → " + branch]
    assert [s.via for s in doc.trace.steps] == [
        "entry",
        "if",
        "properties",
        branch,
        "properties",
        "$dynamicRef",
    ]
    assert doc.trace.steps[-1].node.pointer == "/$defs/t"
    assert doc.trace.steps[-1].parent == 4


def test_recursive_override_and_unevaluated(make, instance):
    examples = Path(__file__).parents[1] / "examples"
    path = instance({"children": [{"typo": "private value"}]})
    doc = build_document(
        examples / "strict-tree.json",
        options=Options(
            instance=path,
            register=[("https://example.com/tree", examples / "tree.json")],
        ),
    )
    assert not doc.trace.valid
    steps = doc.trace.steps
    (step,) = (s for s in steps if s.via == "$dynamicRef")
    assert step.node is doc.roots[0]
    assert step.pointer == "/children/0"
    assert steps[step.parent].node.refs[0].initial is doc.roots[1]
    assert steps[-1].via == "unevaluatedProperties"
    assert steps[-1].pointer == "/children/0/typo"
    assert "private value" not in json.dumps(graph_data(doc)["trace"])


def test_dynamic_bindings_stay_local_and_static_fragments_stay_fixed(make, instance):
    schema = {
        "$id": "https://example.org/root",
        "properties": {"a": {"$ref": "strict"}, "b": {"$ref": "base"}},
        "$defs": {
            "strict": {
                "$id": "strict",
                "$ref": "base",
                "$defs": {"num": {"$dynamicAnchor": "n", "type": "integer"}},
            },
            "base": {
                "$id": "base",
                "properties": {
                    "x": {"$dynamicRef": "#n"},
                    "y": {"$dynamicRef": "#/$defs/n"},
                    "z": {"$dynamicRef": "#s"},
                },
                "$defs": {
                    "n": {"$dynamicAnchor": "n", "type": "string"},
                    "s": {"$anchor": "s", "type": "boolean"},
                },
            },
        },
    }
    doc = make(
        schema,
        instance=instance({"a": {"x": 3, "y": "ok", "z": True}, "b": {"x": "ok"}}),
    )
    assert doc.trace.valid
    hits = [(s.pointer, s.node.name) for s in doc.trace.steps if s.via == "$dynamicRef"]
    assert hits == [("/a/x", "num"), ("/a/y", "n"), ("/a/z", "s"), ("/b/x", "n")]
    payload = graph_data(doc)
    for step in payload["trace"]["steps"]:
        if step["via"] == "$dynamicRef":
            parent = payload["trace"]["steps"][step["parent"]]
            choices = payload["nodes"][parent["node"]]["refs"][0]["choices"]
            assert any(
                target == step["node"]
                and payload["routes"][route - 1][4] == parent["scope"]
                for route, target in choices
            )


@pytest.mark.parametrize(
    ("schema", "value"),
    [
        (
            {"allOf": [{"properties": {"a": True}}], "unevaluatedProperties": False},
            {"a": 1},
        ),
        (
            {
                "anyOf": [
                    {"properties": {"a": True}, "required": ["missing"]},
                    {"properties": {"b": True}},
                ],
                "unevaluatedProperties": False,
            },
            {"a": 1, "b": 2},
        ),
        ({"oneOf": [{"type": "number"}, {"minimum": 1}]}, 2),
        ({"not": {"type": "string"}}, None),
        (
            {"prefixItems": [{"type": "integer"}], "items": {"type": "boolean"}},
            [1, True, 3],
        ),
        (
            {
                "contains": {"type": "string"},
                "minContains": 0,
                "maxContains": 1,
                "unevaluatedItems": False,
            },
            ["a", 1],
        ),
        (
            {
                "prefixItems": [True],
                "contains": {"const": "x"},
                "unevaluatedItems": False,
            },
            [1, "x"],
        ),
        ({"contains": {"const": True}, "maxContains": 1}, [True, True]),
        ({"dependentSchemas": {"a": {"required": ["b"]}}}, {"a": True}),
        ({"propertyNames": {"pattern": "^ok"}}, {"bad": 1}),
        (
            {
                "patternProperties": {"^x": {"type": "number"}},
                "additionalProperties": {"const": 1},
            },
            {"x1": 4, "z": 1},
        ),
        ({"uniqueItems": True}, [True, 1, False, 0]),
        ({"type": "integer", "multipleOf": 0.5}, 2.0),
        (True, False),
        (False, None),
    ],
)
def test_agrees_with_draft_validator(make, instance, schema, value):
    doc = make(schema, instance=instance(value))
    assert doc.trace.valid == Draft202012Validator(schema).is_valid(value)


def test_recursion_and_escaped_instance_pointer(make, instance):
    doc = make(
        {"properties": {"x/y~": {"$ref": "#"}}},
        instance=instance({"x/y~": {"x/y~": {}}}),
    )
    assert doc.trace.valid
    assert doc.trace.steps[-1].pointer == "/x~1y~0/x~1y~0"
    with pytest.raises(ValueError, match="cycle"):
        make({"$ref": "#"}, instance=instance({}))


def test_scope_limits_and_invalid_inputs(make, instance, monkeypatch):
    data = instance({})
    with pytest.raises(ValueError, match="Draft 2020-12"):
        make({}, instance=data, dialect="7")
    with pytest.raises(ValueError, match="single entry"):
        make({}, instance=data, entries=["urn:a", "urn:b"])
    with pytest.raises(ValueError, match="unregistered"):
        make({"$ref": "https://example.org/missing"}, instance=data)
    with pytest.raises(ValueError, match="invalid Draft"):
        make({"required": True}, instance=data)
    monkeypatch.setattr(trace, "MAX_VISITS", 1)
    with pytest.raises(ValueError, match="limit"):
        make({"allOf": [True]}, instance=data)


def test_cli_invalid_still_reports_and_protects_inputs(tmp_path, instance, capsys):
    schema = tmp_path / "schema.json"
    schema.write_text('{"type":"integer"}')
    path = instance("secret")
    output = tmp_path / "report.html"
    args = ["doc", str(schema), "--instance", str(path), "--strict", "-o"]
    assert main([*args, str(output)]) == 1
    assert "Instance invalid" in capsys.readouterr().err
    assert 'id="app"' in output.read_text(encoding="utf-8")
    assert main([*args, str(path)]) == 2
    assert json.loads(path.read_text()) == "secret"
    path.write_text('{"x":1,"x":2}')
    output.write_text("keep")
    assert main([*args, str(output)]) == 2
    assert output.read_text() == "keep"
    path.write_text("4")
    assert main([*args, str(output)]) == 0


@pytest.mark.parametrize(
    ("schema", "data", "expected"),
    [
        ({"maxItems": 1.0}, [1], True),
        ({"minContains": 2.0, "contains": {"type": "string"}}, ["ok", 2], False),
        ({"type": "integer", "multipleOf": 0.123456789}, 1e308, False),
        ({"multipleOf": 0.03}, 0.09, True),
        ({"multipleOf": 1}, 0.1, False),
        ({"pattern": r"^\p{Letter}+$"}, "東京", True),
        ({"patternProperties": {r"^\p{Letter}+$": False}}, {"π": 1}, False),
    ],
)
def test_trace_exact_numbers_and_unicode_patterns(
    make, instance, schema, data, expected
):
    assert make(schema, instance=instance(data)).trace.valid == expected


def test_named_entry_and_hidden_values(make, instance):
    doc = make(
        {
            "$id": "https://example.org/r",
            "$defs": {"other": {"$id": "child", "type": "integer"}},
        },
        entries=["https://example.org/child"],
        instance=instance(None),
    )
    assert not doc.trace.valid
    assert doc.trace.steps[0].node.uri == "https://example.org/child"
    assert doc.trace.steps[0].failure == "type"
