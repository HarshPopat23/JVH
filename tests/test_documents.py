import json
from html.parser import HTMLParser

import pytest

from jvh import render_html
from jvh.explain import D7, D19, D20


@pytest.mark.parametrize(
    ("schema", "kind"),
    [(True, "Always passes"), (False, "Always fails"), ({}, "No type restriction")],
)
def test_minimal(make, schema, kind):
    doc = make(schema)
    assert doc.roots[0].kind == kind
    assert not doc.diagnostics
    assert "Draft 2020-12 · fallback" in render_html(doc)


@pytest.mark.parametrize("dialect", [D7, D19, D20])
def test_tuples(make, dialect):
    entries = [True, {"type": "number"}]
    schema = {"$schema": dialect, "type": "array"}
    modern = dialect == D20
    if modern:
        schema.update(prefixItems=entries, items=False)
    else:
        schema.update(items=entries, additionalItems=False)
    doc = make(schema, dialect="7")
    assert doc.roots[0].dialect == dialect
    assert [n.kind for n in doc.nodes[1:]] == [
        "Always passes",
        "number",
        "Always fails",
    ]
    html = render_html(doc)
    assert (
        "Applies after prefixItems" if modern else "Applies beyond an adjacent tuple"
    ) in html
    assert not doc.diagnostics


def test_draft_separation(make):
    doc = make(
        {
            "$schema": D7 + "#",
            "$ref": "#",
            "properties": {"ghost": {"$ref": "broken"}},
            "$id": "https://ignored/",
        }
    )
    assert len(doc.nodes) == 1
    assert not doc.diagnostics
    assert doc.nodes[0].uri.startswith("file:")
    assert "Ignored beside $ref" in render_html(doc)
    doc = make(
        {
            "$schema": D19,
            "$recursiveAnchor": True,
            "$recursiveRef": "#",
            "prefixItems": [{"$ref": "absent"}],
        }
    )
    assert doc.nodes[0].refs[0].key == "$recursiveRef"
    assert not doc.diagnostics
    assert "recursive scope rebinding" in render_html(doc)
    doc = make(
        {
            "$ref": "#",
            "properties": {"real": True},
            "additionalItems": {"$ref": "absent"},
        }
    )
    assert len(doc.nodes) == 2
    assert not doc.diagnostics


def test_required_and_composition(make):
    doc = make(
        {
            "properties": {
                "details": {
                    "properties": {"item": {"type": ["string", "null"]}},
                    "required": ["item"],
                }
            },
            "allOf": [True],
            "anyOf": [True, False],
            "oneOf": [False, True],
            "not": False,
            "if": True,
            "then": True,
            "else": False,
            "dependentRequired": {"a": ["b"]},
            "dependentSchemas": {"details": {"minProperties": 2}},
            "additionalProperties": False,
            "unevaluatedProperties": False,
        }
    )
    assert doc.nodes[1].required is False
    assert doc.nodes[2].required is True
    assert doc.nodes[2].kind == "string | null"
    assert doc.nodes[2].path == "$.details.item"
    html = render_html(doc)
    for phrase in [
        "Exactly one branch",
        "Every branch",
        "At least one branch",
        "must fail",
        "adjacent if passes",
        "adjacent if fails",
        "its associated keys",
        "whole object",
        "in this same schema object",
        "after successful evaluations",
    ]:
        assert phrase in html


@pytest.mark.parametrize("dialect", [D7, D19, D20])
def test_shared_constraints_and_annotations(make, dialect):
    doc = make(
        {
            "$schema": dialect,
            "pattern": "abc",
            "minLength": 2,
            "maxLength": 4,
            "minimum": 0,
            "maximum": 10,
            "exclusiveMinimum": 0,
            "exclusiveMaximum": 11,
            "multipleOf": 2,
            "uniqueItems": True,
            "minItems": 1,
            "maxItems": 3,
            "contains": True,
            "propertyNames": True,
            "patternProperties": {"abc": False},
            "minProperties": 0,
            "maxProperties": 1,
            "readOnly": True,
            "writeOnly": False,
            "const": 2,
        }
    )
    assert all(note.status == "Explained" for note in doc.nodes[0].notes)
    assert len(doc.nodes) == 4
    assert "Minimum string length" in render_html(doc)


def test_literal_values_and_metadata(make, tmp_path):
    payload = {"$ref": "never", "$id": "https://ghost", "properties": {"z": False}}
    metadata = tmp_path / "metadata.json"
    metadata.write_text('{"custom":"<b>Example</b>"}')
    schema = {
        "properties": {"$ref": False},
        "x-int": 12,
        "custom": payload,
        "array": [payload],
        "enum": [payload],
        "default": payload,
        "examples": [payload],
        "deprecated": True,
    }
    doc = make(schema, keywords=metadata)
    assert not doc.diagnostics
    assert len(doc.nodes) == 2
    assert len(doc.resources) == 1
    assert doc.nodes[1].name == "$ref"
    notes = {n.key: n for n in doc.nodes[0].notes}
    for key in ["x-int", "custom", "array", "enum", "default", "examples"]:
        assert notes[key].value == schema[key]
        assert notes[key].location == "/" + key
    html = render_html(doc)
    assert "&lt;b&gt;Example&lt;/b&gt;" in html
    assert "Schema-authored examples" in html
    assert "Default · metadata only" in html
    assert "Enum choices" in html
    assert "avoid using" in html


def test_custom_dialect_and_required_vocabulary(make, tmp_path):
    uri = "https://example.org/custom"
    meta = tmp_path / "meta.json"
    meta.write_text(
        json.dumps(
            {
                "$schema": D20,
                "$id": uri,
                "$vocabulary": {"urn:private": True, "urn:optional": False},
            }
        )
    )
    doc = make(
        {
            "$schema": uri,
            "properties": {"fake": {"$ref": "missing"}},
            "$ref": "arbitrary",
        },
        register=[(uri, meta)],
        dialect="7",
    )
    assert doc.nodes[0].dialect == uri
    assert len(doc.nodes) == 2
    assert not doc.nodes[0].refs
    assert len(doc.diagnostics) == 2
    assert "Unsupported required vocabulary urn:private" in render_html(doc)
    assert "Display only" in render_html(doc)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.hrefs = []
        self.scripts = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script":
            self.scripts += 1
        assert "src" not in attrs
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if "href" in attrs:
            self.hrefs.append(attrs["href"])


def test_escape_navigation_and_determinism(make):
    attack = '</pre><script>alert("test")</script>'
    schema = {
        "title": attack,
        "description": attack,
        "properties": {attack: {"examples": [attack]}},
        "$defs": {"nested": {"$id": "https://example.org/a", "items": True}},
        "$ref": "javascript:alert(1)",
    }
    doc = make(schema)
    html = render_html(doc)
    assert html == render_html(make(schema))
    assert attack not in html
    assert "innerHTML" not in html
    parser = Links()
    parser.feed(html)
    assert parser.scripts == 1
    assert len(parser.ids) == len(set(parser.ids))
    assert all(href.startswith("#") and href[1:] in parser.ids for href in parser.hrefs)
    for node in doc.nodes:
        assert "#" + node.raw_id in parser.hrefs
        assert node.id in parser.ids
    assert "<summary>" in html
    assert "&lt;/pre&gt;" in html


@pytest.mark.parametrize("dialect", [D19, D20])
def test_modern_array_rules(make, dialect):
    doc = make(
        {
            "$schema": dialect,
            "contains": {"type": "string"},
            "minContains": 0,
            "maxContains": 2,
            "unevaluatedItems": False,
            "contentSchema": True,
        }
    )
    assert not doc.diagnostics
    html = render_html(doc)
    for phrase in [
        "Minimum matches",
        "Maximum matches",
        "remaining array entries",
        "decoded content",
    ]:
        assert phrase in html


def test_dependencies_and_schema_positions(make):
    doc = make({"$schema": D7, "dependencies": {"a": ["b"], "c": {"required": ["d"]}}})
    assert not doc.diagnostics
    assert [n.pointer for n in doc.nodes] == ["", "/dependencies/c"]
    assert "listed peers" in render_html(doc)
    doc = make(
        {
            "$schema": D20,
            "type": {},
            "items": [{"$ref": "never"}],
            "examples": [{"$ref": "never"}],
        }
    )
    assert len(doc.diagnostics) == 2
    assert len(doc.nodes) == 1
    assert "Invalid type declaration" in render_html(doc)


def test_reject_executable_metadata(make, tmp_path):
    path = tmp_path / "keywords"
    path.write_text('{"x-code":{"fn":"do not run"}}')
    with pytest.raises(ValueError, match="mapping names to strings"):
        make({"x-code": True}, keywords=path)
