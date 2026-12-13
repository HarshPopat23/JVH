"""Indexes only documented schema positions. No implicit retrieval."""

import re
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

from .explain import D0, D1, D7, D19, D20, LABELS, escape


def absolute(base, ref):
    if re.search(r"[\s\x00-\x1f]|%(?![0-9a-fA-F]{2})", ref):
        raise ValueError(f"invalid URI reference {ref!r}")
    if ref.startswith("#") or not ref:
        return base + ref
    result = urljoin(base, ref)
    if not urlsplit(result).scheme:
        raise ValueError(f"expected an absolute URI or resolvable reference: {ref}")
    return result


def split(uri):
    base, fragment = urldefrag(uri)
    # Decode the URI layer once, before splitting and unescaping pointer tokens.
    fragment = unquote(fragment, errors="strict")
    if fragment.startswith("/"):
        if re.search(r"~(?![01])", fragment):
            raise ValueError("invalid JSON Pointer escape")
        tokens = [
            token.replace("~1", "/").replace("~0", "~")
            for token in fragment[1:].split("/")
        ]
        fragment = "/" + "/".join(map(escape, tokens))
    return base, fragment


class Index:
    def __init__(self, document):
        self.doc = document
        self.resources = {}
        self.anchors = {}
        self.nodes = {}
        self.dynamic = set()

    def bind(self, table, key, node):
        if key in table and table[key] is not node:
            self.doc.diagnostics.append(f"Ambiguous duplicate identifier {key}")
            table[key] = None
        else:
            table[key] = node

    def add(self, node, root, legacy_anchor):
        self.nodes[node.source, node.pointer] = node
        if not node.relative:
            self.bind(self.resources, node.uri, node)
            if root:
                for alias in dict.fromkeys((node.retrieval, node.source.as_uri())):
                    if alias != node.uri:
                        self.bind(self.resources, alias, node)
        if not isinstance(node.value, dict) or node.dialect not in LABELS:
            return
        if node.dialect == D19 and node.value.get("$recursiveAnchor") is True:
            self.dynamic.add((node.uri, ""))
            self.bind(self.anchors, (node.uri, ""), node)
        if legacy_anchor:
            self.bind(self.anchors, (node.uri, legacy_anchor), node)
        keys = {D7: (), D19: ("$anchor",), D20: ("$anchor", "$dynamicAnchor")}
        for key in keys.get(node.dialect, ()):
            if key not in node.value:
                continue
            name = node.value[key]
            pattern = (
                r"[A-Za-z_][A-Za-z0-9_.-]*"
                if node.dialect == D20
                else r"[A-Za-z][A-Za-z0-9_:.-]*"
            )
            if not isinstance(name, str) or not re.fullmatch(pattern, name):
                self.doc.diagnostics.append(
                    f"{node.uri}#{node.relative}: invalid {key}"
                )
                continue
            anchor = (node.uri, name)
            if self.anchors.get(anchor) is node:
                self.doc.diagnostics.append(f"Ambiguous duplicate anchor {anchor}")
                self.anchors[anchor] = None
            else:
                self.bind(self.anchors, anchor, node)
            if key == "$dynamicAnchor":
                self.dynamic.add(anchor)

    def resource(self, uri):
        if uri not in self.resources:
            raise ValueError(f"unregistered resource {uri} (use --register URI=PATH)")
        node = self.resources[uri]
        if node is None or self.resources.get(node.uri) is None:
            raise ValueError(f"ambiguous resource {uri}")
        return node

    def target(self, base, ref):
        uri, fragment = split(absolute(base, ref))
        root = self.resource(uri)
        if not fragment:
            return root, ""
        if fragment.startswith("/"):
            node = self.nodes.get((root.source, root.pointer + fragment))
            if node is None:
                node = self.expand(root, fragment)
            return node, ""
        key = (root.uri, fragment)
        if key not in self.anchors and root.dialect in (D0, D1):
            if root.value.get("fragmentResolution", "dot-delimited") == "dot-delimited":
                pointer = "/" + "/".join(escape(token) for token in fragment.split("."))
                node = self.nodes.get((root.source, root.pointer + pointer))
                return (node if node is not None else self.expand(root, pointer)), ""
        if key not in self.anchors:
            raise ValueError(f"missing anchor #{fragment} in {root.uri}")
        if self.anchors[key] is None:
            raise ValueError(f"ambiguous anchor #{fragment} in {root.uri}")
        return self.anchors[key], fragment if key in self.dynamic else ""

    def link(self):
        for node in self.doc.nodes:
            for ref in node.refs:
                try:
                    ref.initial, name = self.target(node.uri, ref.literal)
                    if (
                        ref.key == "$recursiveRef"
                        and ref.literal == "#"
                        and (ref.initial.uri, "") in self.dynamic
                    ):
                        ref.dynamic = "$recursive"
                    if ref.key == "$dynamicRef":
                        ref.dynamic = name
                except ValueError as exc:
                    ref.error = str(exc)
                    self.doc.diagnostics.append(
                        f"{node.uri}#{node.relative}/{ref.key} → {ref.literal!r}: {exc}"
                    )
