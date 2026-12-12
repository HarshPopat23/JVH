"""Graph reachability, scope changes and explicit incompleteness."""

from pathlib import Path

import pytest

from jvh import Options, build_document, discovery, render_html
from jvh.cli import main

EXAMPLES = Path(__file__).parents[1] / "examples"
BASE = "https://example.com/tree"
STRICT = "https://example.com/strict-tree"


def sites(doc):
    return {n.pointer: r for n in doc.nodes for r in n.refs if r.key == "$dynamicRef"}


def test_entry_isolation_and_verified_tree():
    doc = build_document(
        EXAMPLES / "tree.json",
        options=Options(
            register=[(STRICT, EXAMPLES / "strict-tree.json")], auto_contexts=True
        ),
    )
    site = sites(doc)["/properties/children/items"]
    assert [c.selected.uri for c in site.selections] == [BASE]
    assert doc.discovery.complete
    assert doc.discovery.sites == 1
    assert not site.selections[0].route.previous
    doc = build_document(
        EXAMPLES / "tree.json",
        options=Options(
            register=[(STRICT, EXAMPLES / "strict-tree.json")],
            entries=[BASE, STRICT, STRICT],
            contexts=EXAMPLES / "contexts.json",
        ),
    )
    site = sites(doc)["/properties/children/items"]
    assert [c.selected.uri for c in site.selections] == [BASE, STRICT]
    assert site.selections[1].route.previous.target.uri == STRICT
    assert len(next(n for n in doc.nodes if n.refs).contexts) == 2
    assert "demonstrated path" in render_html(doc)


def test_converging_paths_and_scope_changes(make):
    doc = make(
        {
            "$id": "https://example.org/root",
            "anyOf": [{"$ref": "shared"}, {"$ref": "outer"}, {"$ref": "shared"}],
            "$defs": {
                "outer": {
                    "$id": "outer",
                    "$ref": "middle",
                    "$defs": {"override": {"$dynamicAnchor": "x", "$ref": "shared"}},
                },
                "middle": {"$id": "middle", "$dynamicAnchor": "x", "$ref": "shared"},
                "shared": {
                    "$id": "shared",
                    "$dynamicAnchor": "x",
                    "properties": {"item": {"$dynamicRef": "#x"}},
                },
                "unreachable": {
                    "$id": "never",
                    "$dynamicAnchor": "x",
                    "$ref": "shared",
                },
            },
        },
        auto_contexts=True,
    )
    assert not doc.diagnostics
    site = sites(doc)["/$defs/shared/properties/item"]
    assert [s.selected.pointer for s in site.selections] == [
        "/$defs/shared",
        "/$defs/outer/$defs/override",
    ]
    html = render_html(doc)
    assert "2 discovered contexts" in html
    for s in site.selections:
        assert f'id="route-{s.route.number}"' in html
        assert f'id="scope-{s.route.scope}"' in html
    assert doc.discovery.states < 20


def test_follow_selected_edge_not_initial_and_nested_resource(make):
    doc = make(
        {
            "$id": "https://e.test/main",
            "properties": {
                "inner": {
                    "$id": "inner",
                    "$dynamicRef": "base#x",
                    "$defs": {
                        "override": {"$dynamicAnchor": "x", "$dynamicRef": "other#y"}
                    },
                }
            },
            "$defs": {
                "base": {"$id": "base", "$dynamicAnchor": "x", "$dynamicRef": "#x"},
                "other": {"$id": "other", "$dynamicAnchor": "y", "$ref": "inner"},
            },
        },
        auto_contexts=True,
    )
    assert doc.discovery.complete
    choices = sites(doc)
    assert not choices["/$defs/base"].selections
    child = choices["/properties/inner/$defs/override"].selections[0]
    assert child.selected.pointer == "/$defs/other"
    assert child.route.keyword == "$dynamicRef"
    assert child.route.previous.keyword == "properties"


@pytest.mark.parametrize(
    "literal", ["target#x", "target#/$defs/part", "target#%2F$defs%2Fpart"]
)
def test_static_initial_target_stays_fixed(make, literal):
    doc = make(
        {
            "$id": "https://e.test/start",
            "$dynamicAnchor": "x",
            "$dynamicRef": literal,
            "$defs": {"target": {"$id": "target", "$defs": {"part": {"$anchor": "x"}}}},
        },
        auto_contexts=True,
    )
    site = sites(doc)[""]
    assert site.selections[0].selected is site.initial
    assert site.initial.pointer == "/$defs/target/$defs/part"


def test_unapplied_locations_and_unresolved(make):
    doc = make(
        {
            "$dynamicAnchor": "x",
            "$dynamicRef": "#missing",
            "$defs": {"unused": {"$dynamicRef": "#x"}},
            "contentSchema": {"$dynamicRef": "#x"},
            "then": {"$dynamicRef": "#x"},
            "examples": [{"$dynamicRef": "#x"}],
            "x-extra": {"$dynamicRef": "#x"},
        },
        auto_contexts=True,
    )
    assert len(sites(doc)) == 4
    assert not any(r.selections for r in sites(doc).values())
    assert not doc.discovery.complete
    assert "missing anchor" in doc.diagnostics[0]


def test_different_bindings_same_target_are_distinct(make):
    doc = make(
        {
            "$id": "https://e.test/root",
            "anyOf": [{"$ref": "a"}, {"$ref": "b"}],
            "$defs": {
                "a": {"$id": "a", "$dynamicAnchor": "y", "$ref": "shared"},
                "b": {"$id": "b", "$dynamicAnchor": "y", "$ref": "shared"},
                "shared": {
                    "$id": "shared",
                    "$dynamicAnchor": "x",
                    "$dynamicRef": "#x",
                    "properties": {"nested": {"$dynamicRef": "a#y"}},
                },
            },
        },
        auto_contexts=True,
    )
    refs = sites(doc)
    assert len(refs["/$defs/shared"].selections) == 2
    assert {
        s.selected.pointer for s in refs["/$defs/shared/properties/nested"].selections
    } == {"/$defs/a", "/$defs/b"}


@pytest.mark.parametrize("limit", ["MAX_STATES", "MAX_BINDINGS"])
def test_budget_is_visible_and_strict_preserves_output(tmp_path, monkeypatch, limit):
    monkeypatch.setattr(discovery, limit, 0)
    output = tmp_path / "schema.html"
    output.write_text("previous")
    args = ["doc", str(EXAMPLES / "tree.json"), "--auto-contexts", "-o", str(output)]
    assert main([*args, "--strict"]) == 3
    assert output.read_text() == "previous"
    assert main(args) == 0
    assert "Dynamic discovery incomplete" in output.read_text(encoding="utf-8")


def test_entries_cli_and_bad_entry(tmp_path):
    output = tmp_path / "docs.html"
    args = [
        "doc",
        str(EXAMPLES / "tree.json"),
        "--register",
        f"{STRICT}={EXAMPLES / 'strict-tree.json'}",
        "--strict",
        "--entry",
        BASE,
        "-o",
        str(output),
    ]
    assert main([*args, "--entry", "urn:unknown"]) == 3
    assert not output.exists()
    assert main([*args, "--entry", STRICT]) == 0
    html = output.read_text(encoding="utf-8")
    assert "2 discovered contexts" in html
    assert "Dynamic contexts · complete" in html


def test_cross_dialect_and_ambiguous_scope(make):
    other = make(
        {"$schema": "https://json-schema.org/draft/2019-09/schema"}, auto_contexts=True
    )
    assert not other.discovery.complete
    assert "2020-12" in other.diagnostics[0]
    doc = make(
        {
            "$id": "https://e.test/main",
            "$dynamicRef": "other#x",
            "$defs": {
                "a": {"$dynamicAnchor": "x"},
                "b": {"$dynamicAnchor": "x"},
                "c": {"$id": "other", "$dynamicAnchor": "x"},
            },
        },
        auto_contexts=True,
    )
    assert not doc.discovery.complete
    assert not sites(doc)[""].selections
