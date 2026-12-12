import json
import socket

import pytest

from jvh import render_html
from jvh.explain import D7


def test_escaped_tokens_and_literal_percent(make):
    doc = make(
        {
            "properties": {"a/b~ c": True, "%2F": False, "~1": True, "": False},
            "allOf": [
                {"$ref": s}
                for s in [
                    "#%2Fproperties%2Fa~1b~0%20c",
                    "#/properties/%252F",
                    "#/properties/~01",
                    "#/properties/",
                ]
            ],
        }
    )
    assert not doc.diagnostics
    assert [n.refs[0].initial for n in doc.nodes if n.refs] == doc.nodes[1:5]
    assert doc.nodes[1].relative == "/properties/a~1b~0 c"


def test_nested_resource_base_and_cycle(make, tmp_path):
    remote = tmp_path / "remote file.json"
    remote.write_text(
        json.dumps(
            {
                "$id": "https://canonical.test/schema",
                "$anchor": "top",
                "$ref": "https://host/a#inner",
            }
        )
    )
    doc = make(
        {
            "$id": "https://host/root",
            "$defs": {
                "child": {"$id": "a", "$anchor": "inner", "items": {"$ref": "two#top"}}
            },
            "$ref": "#/$defs/child/items",
        },
        register=[("https://host/two", remote), ("https://mirror/", remote)],
    )
    assert not doc.diagnostics
    root, nested, child, remote_node = doc.nodes
    assert root.refs[0].initial is child
    assert child.uri == "https://host/a"
    assert child.pointer == "/$defs/child/items"
    assert child.relative == "/items"
    assert child.raw_id == nested.raw_id
    assert child.refs[0].initial is remote_node
    assert remote_node.refs[0].initial is nested
    assert render_html(doc).count(f'id="{nested.id}"') == 1


def test_legacy_fragment(make):
    doc = make(
        {
            "$schema": D7,
            "definitions": {"x": {"$id": "#part"}},
            "$refIgnored": 0,
            "items": {"$ref": "#part"},
        }
    )
    assert doc.nodes[-1].refs[0].initial is doc.nodes[1]


def test_ambiguous_retrieval_and_anchors(make, tmp_path):
    files = [tmp_path / name for name in ["a", "b"]]
    for path in files:
        path.write_text("{}")
    doc = make({"$ref": "urn:foo"}, register=[("urn:foo", p) for p in files])
    assert "ambiguous resource" in doc.nodes[0].refs[0].error
    assert len({n.id for n in doc.nodes}) == 3
    doc = make(
        {"$defs": {"a": {"$anchor": "abc"}, "b": {"$anchor": "abc"}}, "$ref": "#abc"}
    )
    assert "ambiguous anchor" in doc.nodes[0].refs[0].error


@pytest.mark.parametrize(
    "ref",
    [
        "https://unregistered.test",
        "file:///etc/passwd",
        "#/examples/0",
        "#/bad~3",
        "#%ff",
        "http://[",
        "#unknown",
    ],
)
def test_unavailable_never_retrieved(make, ref, monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a: pytest.fail("used DNS"))
    monkeypatch.setattr(socket, "socket", lambda *a: pytest.fail("opened socket"))
    doc = make({"$ref": ref, "examples": [{}]})
    assert doc.diagnostics
    assert doc.nodes[0].refs[0].initial is None
    assert "Unresolved" in render_html(doc)


def test_registered_resources_by_canonical_and_retrieval_uri(make, tmp_path):
    path = tmp_path / "one"
    path.write_text('{"$id":"https://canonical.test/one","$anchor":"here"}')
    doc = make(
        {
            "allOf": [
                {"$ref": u + "#here"}
                for u in ["https://canonical.test/one", "urn:a", "urn:b", path.as_uri()]
            ]
        },
        register=[("urn:a", path), ("urn:b", path)],
    )
    assert not doc.diagnostics
    assert len(doc.resources) == 2
    assert all(n.refs[0].initial is doc.roots[1] for n in doc.nodes if n.refs)


def test_cross_dialect_resource(make):
    doc = make(
        {"$defs": {"child": {"$id": "urn:legacy", "$schema": D7, "items": [True]}}}
    )
    assert not doc.diagnostics
    assert doc.nodes[2].dialect == D7
    assert doc.nodes[2].relative == "/items/0"
    assert doc.nodes[2].pointer == "/$defs/child/items/0"
