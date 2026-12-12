"""Check the large instance traces against offline validation and reference lookup."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from jvh import Options, build_document


def check(expected):
    fixture = Path(__file__).with_name("large.schema.json")
    name = "valid" if expected else "invalid"
    instance = fixture.with_name(f"large.{name}.json")
    doc = build_document(fixture, options=Options(instance=instance))
    root = doc.roots[0]
    trace = doc.trace
    assert len(doc.source_text[root.source].splitlines()) == 114778
    assert doc.discovery.complete and doc.discovery.selections == 102456
    assert not doc.diagnostics
    registry = (
        Registry().with_resource(root.uri, Resource.from_contents(root.value)).crawl()
    )
    # Enter through a reference so the pre-crawled root stays in the registry.
    other = Draft202012Validator({"$ref": root.uri}, registry=registry)
    assert other.is_valid(json.loads(instance.read_text(encoding="utf-8"))) == expected
    assert trace.valid == expected

    resolvers = []
    hits = {}
    decisions = {}
    count = 0
    for i, step in enumerate(trace.steps):
        if i == 0:
            assert step.parent is None
            resolver = registry.resolver(root.uri)
        else:
            assert step.parent < i
            parent = trace.steps[step.parent]
            resolver = resolvers[step.parent]
            if step.via in ("$ref", "$dynamicRef"):
                resolved = resolver.lookup(parent.node.value[step.via])
                assert resolved.contents is step.node.value, (i, step.pointer)
                resolver = resolved.resolver
            if step.via == "$dynamicRef":
                count += 1
                hits.setdefault(step.pointer, set()).add(step.node.uri)
            if step.via in ("then", "else"):
                decisions.setdefault(step.pointer, set()).add(step.via)
        resolvers.append(resolver)
    base = "https://jvh.example/workflow/"
    assert hits["/locked/owner"] == {base + "profiles/locked"}
    if expected:
        assert hits["/base/owner"] == {base + "core"}
        assert hits["/audit/owner"] == {base + "profiles/audit"}
        assert hits["/strict/owner"] == {base + "profiles/strict"}
        assert hits["/base/target"] == {base + "zones/east"}
        assert hits["/locked/next/owner"] == {base + "profiles/locked"}
        assert decisions["/base"] == {"else"}
        assert decisions["/audit"] == {"then"}
        assert decisions["/locked"] == {"then"}
    else:
        assert any(
            s.pointer == "/locked/owner/verified" and s.failure == "const"
            for s in trace.steps
        )
    print(
        f"PASS {name} · {len(trace.steps):,} visits · {count} dynamic reference visits"
    )


if __name__ == "__main__":
    check(True)
    check(False)
