"""Replay every large-fixture selection using the offline referencing resolver."""

from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from jvh import Options, build_document


def check():
    path = Path(__file__).with_name("large.schema.json")
    if len(path.read_bytes().splitlines()) <= 100_000:
        raise SystemExit("Expected more than 100,000 lines")
    doc = build_document(path, options=Options(auto_contexts=True))
    if doc.diagnostics or not doc.discovery.complete:
        raise SystemExit(f"Incomplete discovery: {doc.diagnostics[:5]}")
    Draft202012Validator.check_schema(doc.roots[0].value)
    replay(doc, 17_076)


def replay(doc, expected_sites):
    root = doc.roots[0]
    registry = (
        Registry().with_resource(root.uri, Resource.from_contents(root.value)).crawl()
    )
    resolvers = {}
    for route in doc.discovery.routes:
        if not route.previous:
            resolvers[route.number] = registry.resolver(route.target.uri)
            continue
        parent = resolvers[route.previous.number]
        literal = route.source.value[route.keyword]
        resolved = parent.lookup(literal)
        if resolved.contents is not route.target.value:
            raise SystemExit(f"Wrong intermediate resource on path {route.number}")
        resolvers[route.number] = resolved.resolver

    sites = selections = 0
    for node in doc.nodes:
        for ref in node.refs:
            if ref.key != "$dynamicRef":
                continue
            sites += 1
            if len(ref.selections) != 6:
                raise SystemExit(f"Expected six contexts at {node.pointer}")
            for selection in ref.selections:
                number = selection.route.number
                actual = resolvers[number].lookup(ref.literal)
                if actual.contents is not selection.selected.value:
                    raise SystemExit(
                        f"Selection mismatch on path {number} at {node.pointer}"
                    )
                selections += 1
    if (sites, selections) != (expected_sites, 6 * expected_sites):
        raise SystemExit(f"Unexpected counts: {sites}, {selections}")
    print(f"PASS  Verified {selections:,} selections at {sites:,} sites.")


if __name__ == "__main__":
    check()
