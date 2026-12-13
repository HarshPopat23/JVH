"""Finite exploration of possible Draft 2020-12 dynamic scopes."""

from collections import defaultdict, deque

from .explain import D19, D20, LABELS
from .model import Discovery, Route, Selection

MAX_STATES = 1_000_000
MAX_BINDINGS = 1_000_000


class DiscoveryLimit(Exception):
    """Stop before exhausting the configured exploration budget."""


class Scopes:
    """Intern equivalent outermost bindings independently of traversal order."""

    def __init__(self, index, result):
        self.unlimited = index.doc.unlimited
        self.local = defaultdict(dict)
        self.resources = index.resources
        names = {r.dynamic for n in index.doc.nodes for r in n.refs if r.dynamic}
        for uri, name in sorted(index.dynamic):
            binding = "$recursive" if name == "" else name
            if binding in names:
                self.local[uri][binding] = index.anchors[uri, name]
        self.scopes = result.scopes
        self.scopes[0] = {}
        self.ids = {frozenset(): 0}
        self.transitions = {}
        self.size = 0

    def enter(self, scope, uri):
        node = self.resources.get(uri)
        reset_recursive = node is not None and not (
            node.dialect == D19
            and isinstance(node.value, dict)
            and node.value.get("$recursiveAnchor") is True
        )
        if uri not in self.local and not (
            reset_recursive and "$recursive" in self.scopes[scope]
        ):
            return scope
        key = scope, uri
        if key not in self.transitions:
            # The first resource declaring each dynamic name wins. Later
            # declarations cannot affect this path or any of its descendants.
            merged = self.local[uri] | self.scopes[scope]
            if reset_recursive:
                merged.pop("$recursive", None)
            bindings = frozenset(merged.items())
            if bindings not in self.ids:
                self.size += len(merged)
                if not self.unlimited and self.size > MAX_BINDINGS:
                    raise DiscoveryLimit(f"exceeded {MAX_BINDINGS} scope bindings")
                number = len(self.scopes)
                self.ids[bindings] = number
                self.scopes[number] = merged
            self.transitions[key] = self.ids[bindings]
        return self.transitions[key]


def applicators(node):
    for keyword, children in node.groups.items():
        if keyword in ("$defs", "definitions", "$referenced", "contentSchema"):
            continue
        if keyword in ("then", "else") and "if" not in node.groups:
            continue
        for child in children:
            yield keyword, child


def discover(index, entries):
    doc = index.doc
    result = doc.discovery = Discovery(complete=not doc.diagnostics)
    scopes = Scopes(index, result)
    roots = {}
    if entries:
        for uri in entries:
            try:
                root = index.resource(uri)
            except ValueError as exc:
                doc.diagnostics.append(f"Discovery entry {uri}: {exc}")
                result.complete = False
            else:
                roots[root] = None
    else:
        roots[doc.roots[0]] = None

    unsupported = set()
    queue = deque()
    seen = set()

    def enqueue(node, scope, route=None, source=None, keyword="entry"):
        if node.dialect not in LABELS or index.resources.get(node.uri) is None:
            if node.uri not in unsupported:
                unsupported.add(node.uri)
                doc.diagnostics.append(
                    f"Discovery skipped {node.uri}: requires an unambiguous supported resource"
                )
                result.complete = False
            return
        if not source or source.uri != node.uri:
            scope = scopes.enter(scope, node.uri)
        state = node, scope
        if state in seen:
            return
        if not doc.unlimited and len(seen) >= MAX_STATES:
            raise DiscoveryLimit(f"exceeded {MAX_STATES} states")
        seen.add(state)
        if (
            not source
            or source.uri != node.uri
            or keyword in ("$ref", "$dynamicRef", "$recursiveRef")
        ):
            route = Route(len(result.routes) + 1, scope, node, route, source, keyword)
            result.routes.append(route)
        queue.append((node, scope, route))

    try:
        for root in roots:
            # Preserve independent entry witnesses even for identical bindings.
            seen.clear()
            enqueue(root, 0)
            while queue:
                if not doc.unlimited and result.states >= MAX_STATES:
                    raise DiscoveryLimit(f"exceeded {MAX_STATES} states")
                node, scope, route = queue.popleft()
                result.states += 1
                for ref in node.refs:
                    if not ref.initial:
                        continue
                    target = ref.initial
                    if ref.key in ("$dynamicRef", "$recursiveRef"):
                        if ref.dynamic:
                            target = result.scopes[scope].get(ref.dynamic, target)
                            if target is None:  # ambiguous anchor, already diagnosed
                                continue
                        if not ref.selections:
                            result.sites += 1
                        ref.selections.append(Selection(route, target))
                        result.selections += 1
                    enqueue(target, scope, route, node, ref.key)
                for keyword, child in applicators(node):
                    enqueue(child, scope, route, node, keyword)
    except DiscoveryLimit as exc:
        doc.diagnostics.append(f"Dynamic discovery incomplete: {exc}")
        result.complete = False
