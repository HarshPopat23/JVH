"""Verify explicit reference paths. No inference about instance evaluation."""

from referencing import Registry
from referencing.exceptions import Unresolvable
from referencing.jsonschema import DRAFT202012, DRAFT201909, lookup_recursive_ref

from .explain import D19, D20
from .model import Context
from .registry import absolute, split


def site(index, start, coordinate, keyword):
    uri, pointer = split(absolute("", coordinate))
    parent, sep, key = pointer.rpartition("/")
    if not sep or key != keyword or not pointer.startswith("/"):
        raise ValueError(f"expected a pointer to {keyword}")
    root = index.resource(uri)
    node = index.nodes.get((root.source, root.pointer + parent))
    if node is None or node.uri != start.uri or node.source != start.source:
        raise ValueError(f"disconnected resource at {coordinate}")
    # Descend only through applicators within this resource. Definitions need a jump.
    pending = [start]
    while pending:
        current = pending.pop()
        if current is node:
            break
        for group, children in current.groups.items():
            if group in ("then", "else") and "if" not in current.groups:
                continue
            if group not in ("$defs", "definitions", "$referenced", "contentSchema"):
                pending.extend(child for child in children if child.uri == start.uri)
    else:
        raise ValueError(f"disconnected site at {coordinate}")
    edge = next((r for r in node.refs if r.key == keyword), None)
    if not edge or not edge.initial:
        raise ValueError(f"missing or unresolved site {coordinate}")
    return node, edge


def select(index, scope, ref):
    if not ref.dynamic:
        return ref.initial
    if ref.key == "$recursiveRef":
        registry = Registry()
        for uri in dict.fromkeys([*scope, ref.initial.uri]):
            node = index.resource(uri)
            registry = registry.with_resource(
                uri, DRAFT201909.create_resource(node.value)
            )
        resolver = registry.resolver(scope[0])
        for uri in scope[1:]:
            resolver = resolver.lookup(uri).resolver
        selected = lookup_recursive_ref(resolver).contents
        return next(
            node
            for node in index.resources.values()
            if node is not None and node.value is selected
        )
    # Project just the verified named anchors into an offline Registry. This
    # avoids crawling unknown payloads or letting a duplicate overwrite a name.
    name = ref.dynamic
    registry = Registry()
    for uri in dict.fromkeys([*scope, ref.initial.uri]):
        key = (uri, name)
        if key in index.anchors and index.anchors[key] is None:
            raise ValueError(f"ambiguous anchor {uri}#{name}")
        schema = {"$id": uri}
        if key in index.dynamic:
            schema["$dynamicAnchor"] = name
        registry = registry.with_resource(uri, DRAFT202012.create_resource(schema))
    resolver = registry.resolver(scope[0])
    for uri in scope[1:]:
        resolver = resolver.lookup(uri).resolver
    selected = resolver.lookup(f"{ref.initial.uri}#{name}").contents
    return index.anchors[selected["$id"], name]


def demonstrate(index, cases):
    if not isinstance(cases, list):
        raise ValueError(
            "--contexts expects an array of paths"
        )  # noqa: TRY004 - invalid input file
    if not index.doc.unlimited and len(cases) > 64:
        raise ValueError("--contexts expects an array of at most 64 paths")
    for i, case in enumerate(cases):
        if (
            not isinstance(case, dict)
            or not all(
                isinstance(case.get(k), str) and case[k]
                for k in ("entry", "label", "target")
            )
            or not isinstance(case.get("steps"), list)
            or (not index.doc.unlimited and len(case["steps"]) > 64)
            or not all(isinstance(s, str) for s in case["steps"])
        ):
            raise ValueError(
                f"invalid context {i}: expected label, entry, steps and target"
            )
        try:
            current = index.resource(case["entry"])
            scope = [current.uri]
            if current.dialect not in (D19, D20):
                raise ValueError("contexts require Draft 2019-09 or 2020-12")
            for step in case["steps"]:
                _, edge = site(index, current, step, "$ref")
                current = edge.initial
                if current.dialect not in (D19, D20):
                    raise ValueError("contexts require Draft 2019-09 or 2020-12")
                scope.append(current.uri)
            keyword = "$recursiveRef" if current.dialect == D19 else "$dynamicRef"
            node, edge = site(index, current, case["target"], keyword)
            selected = select(index, scope, edge)
            node.contexts.append(
                Context(
                    case["label"],
                    case["entry"],
                    case["steps"] + [case["target"]],
                    scope,
                    selected,
                )
            )
        except (ValueError, Unresolvable) as exc:
            index.doc.diagnostics.append(f"Context {case['label']}: {exc}")
