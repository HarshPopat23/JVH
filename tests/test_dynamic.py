import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from jvh import Options, build_document, render_html

EXAMPLES = Path(__file__).parents[1] / "examples"
BASE = "https://example.com/tree"
STRICT = "https://example.com/strict-tree"


def sample(name):
    return json.loads((EXAMPLES / name).read_text())


def test_offline_validation_and_contexts():
    tree, strict = sample("tree.json"), sample("strict-tree.json")
    registry = Registry().with_resources(
        (s["$id"], Resource.from_contents(s)) for s in (tree, strict)
    )
    instance = {"children": [{"typo": 1}]}
    assert Draft202012Validator(tree, registry=registry).is_valid(instance)
    errors = list(Draft202012Validator(strict, registry=registry).iter_errors(instance))
    assert any(
        list(e.path) == ["children", 0] and e.validator == "unevaluatedProperties"
        for e in errors
    )
    assert Draft202012Validator(strict, registry=registry).is_valid(
        {"children": [{"data": 1}]}
    )
    doc = build_document(
        EXAMPLES / "tree.json",
        options=Options(
            register=[(STRICT, EXAMPLES / "strict-tree.json")],
            contexts=EXAMPLES / "contexts.json",
        ),
    )
    assert not doc.diagnostics
    site = next(n for n in doc.nodes if n.contexts)
    assert site.refs[0].initial is doc.roots[0]
    assert [c.selected for c in site.contexts] == doc.roots
    assert [c.scope for c in site.contexts] == [[BASE], [STRICT, BASE]]
    assert [c.label for c in site.contexts] == ["Base", "Strict"]
    html = render_html(doc)
    for context in site.contexts:
        assert f"{context.label} · demonstrated path" in html
        assert f'Selected target <a href="#{context.selected.id}">' in html
    assert "Context dependent" in html


def modified(tmp_path, base, cases):
    path = tmp_path / "base"
    path.write_text(json.dumps(base))
    other = tmp_path / "other"
    other.write_text('{"$dynamicAnchor": "node"}')
    contexts = tmp_path / "cases"
    contexts.write_text(json.dumps(cases))
    return build_document(
        path,
        options=Options(
            register=[
                ("https://example.com/unrelated", other),
                (STRICT, EXAMPLES / "strict-tree.json"),
            ],
            contexts=contexts,
        ),
    )


@pytest.mark.parametrize("mode", ["plain", "pointer", "dynamic", "missing"])
def test_initial_fragment_and_scope(tmp_path, mode):
    base = sample("tree.json")
    if mode in ("plain", "missing"):
        del base["$dynamicAnchor"]
    if mode == "plain":
        base["$anchor"] = "node"
    if mode == "pointer":
        base["properties"]["children"]["items"]["$dynamicRef"] = "#"
    doc = modified(tmp_path, base, sample("contexts.json"))
    node = next(n for n in doc.nodes if n.refs)
    if mode == "missing":
        assert node.refs[0].initial is None
        assert "missing anchor" in node.refs[0].error
        assert not node.contexts
    else:
        assert not doc.diagnostics
        assert node.contexts[0].selected.uri == BASE
        assert node.contexts[1].selected.uri == (STRICT if mode == "dynamic" else BASE)


def test_reject_disconnected_paths(tmp_path):
    base = sample("tree.json")
    base["$defs"] = {"other": {"$ref": "#"}}
    cases = sample("contexts.json")
    cases[1]["steps"] = []
    cases[0]["steps"] = [BASE + "#/$defs/other/$ref"]
    doc = modified(tmp_path, base, cases)
    assert len(doc.diagnostics) == 2
    assert all("disconnected" in message for message in doc.diagnostics)
    assert not any(n.contexts for n in doc.nodes)


def test_outermost_dynamic_anchor_through_intermediate(tmp_path):
    outer = "https://example.com/outer"
    start = tmp_path / "outer.json"
    start.write_text(
        json.dumps(
            {
                "$id": outer,
                "$ref": STRICT,
                "$defs": {"candidate": {"$dynamicAnchor": "node"}},
            }
        )
    )
    case = sample("contexts.json")[1]
    case["entry"] = outer
    case["steps"].insert(0, outer + "#/$ref")
    path = tmp_path / "contexts.json"
    path.write_text(json.dumps([case]))
    doc = build_document(
        start,
        options=Options(
            register=[
                (BASE, EXAMPLES / "tree.json"),
                (STRICT, EXAMPLES / "strict-tree.json"),
            ],
            contexts=path,
        ),
    )
    assert not doc.diagnostics
    context = next(n.contexts[0] for n in doc.nodes if n.contexts)
    assert context.scope == [outer, STRICT, BASE]
    assert context.selected.uri == outer
    assert context.selected.relative == "/$defs/candidate"


def test_graph_only(make):
    doc = make(sample("tree.json"))
    html = render_html(doc)
    assert "Context dependent" in html
    assert "Selected target" not in html
