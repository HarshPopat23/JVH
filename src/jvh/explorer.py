"""Compact, self-contained transport for the optional browser explorer."""

import base64
import json
import re
import zlib
from collections.abc import Iterator

import simplejson

from . import deepjson
from .explain import escape, group_meaning
from .traversal import drive

# The input has already passed JSON decoding, uniqueness and depth checks.
# Walk its tokens once to keep original line numbers, including blank lines.
TOKENS = re.compile(r'"(?:[^"\\]|\\.)*"|[{}\[\]]|[^"\s,\[\]{}:]+|\n')


def locations(text, pointers):
    line = 1
    spans = {}
    tokens = TOKENS.finditer(text)

    def take():
        nonlocal line
        for token in tokens:
            if token[0] != "\n":
                return token[0]
            line += 1
        raise ValueError("Unexpected end of source")

    def visit(pointer, token):
        start = line
        if token == "{":
            while (key := take()) != "}":
                yield visit(pointer + "/" + escape(json.loads(key)), take())
        elif token == "[":
            i = 0
            while (item := take()) != "]":
                yield visit(f"{pointer}/{i}", item)
                i += 1
        if pointer in pointers:
            spans[pointer] = (start, line)

    drive(visit("", take()))
    return spans


def trace_data(doc, ids, rows):
    trace = doc.trace
    # Runtime scope IDs follow execution order. Match by effective bindings,
    # never by the numeric ID assigned during static breadth-first discovery.
    contexts = {
        frozenset(bindings.items()): number
        for number, bindings in doc.discovery.scopes.items()
    }
    scopes = {
        n: contexts[frozenset(bindings.items())] for n, bindings in trace.scopes.items()
    }
    return {
        "name": trace.name,
        "mode": trace.mode,
        "valid": trace.valid,
        "steps": rows(
            {
                "node": ids[s.node],
                "parent": s.parent,
                "via": s.via,
                "pointer": s.pointer,
                "scope": scopes[s.scope],
                "failure": s.failure,
                "checks": s.checks,
                "decisions": s.decisions,
            }
            for s in trace.steps
        ),
    }


def graph_data(doc, *, stream=False):
    # Defer large tables until compression, retaining the ordinary dict/list
    # representation for callers that want to inspect the complete payload.
    rows = iter if stream else list
    pointers = {root.source: set() for root in doc.roots}
    for node in doc.nodes:
        pointers[node.source].add(node.pointer)
    ids = {node: i for i, node in enumerate(doc.nodes)}
    files = []
    positions = {}
    for root in doc.roots:
        text = doc.source_text[root.source].replace("\r\n", "\n").replace("\r", "\n")
        positions[root.source] = len(files), locations(text, pointers.pop(root.source))
        files.append({"name": root.name, "text": text.split("\n"), "root": ids[root]})

    def record(node):
        file, spans = positions[node.source]
        return {
            "id": node.id,
            "file": file,
            "lines": spans[node.pointer],
            "name": node.title if not node.pointer and node.title else node.name,
            "title": node.title,
            "kind": node.kind,
            "description": node.description,
            "required": node.required,
            "uri": node.uri,
            "pointer": node.pointer,
            "relative": node.relative,
            "path": node.path,
            "dialect": node.dialect,
            "groups": [
                [k, group_meaning(node, k), [ids[c] for c in children]]
                for k, children in node.groups.items()
            ],
            "notes": [
                [
                    n.key,
                    n.meaning,
                    deepjson.dumps(n.value)
                    if doc.unlimited
                    else simplejson.dumps(n.value, ensure_ascii=False),
                    n.status,
                ]
                for n in node.notes
            ],
            "refs": [
                {
                    "key": r.key,
                    "literal": r.literal,
                    "initial": ids.get(r.initial),
                    "error": r.error,
                    "dynamic": r.dynamic,
                    "choices": [
                        [s.route.number, ids[s.selected]] for s in r.selections
                    ],
                }
                for r in node.refs
            ],
        }

    auto = doc.discovery
    return {
        "nodes": rows(record(node) for node in doc.nodes),
        "trace": trace_data(doc, ids, rows) if doc.trace else None,
        "files": files,
        "diagnostics": doc.diagnostics,
        "complete": auto.complete if auto else None,
        "sites": auto.sites if auto else 0,
        "routes": rows(
            [
                r.previous.number if r.previous else 0,
                ids.get(r.source),
                r.keyword,
                ids[r.target],
                r.scope,
            ]
            for r in auto.routes
        )
        if auto
        else [],
        "scopes": {
            k: [[name, ids.get(binding)] for name, binding in scope.items()]
            for k, scope in auto.scopes.items()
        }
        if auto
        else {},
    }


def payload(value):
    """Stream table rows and source lines. Payload nesting is fixed by JVH."""
    if isinstance(value, dict):
        yield "{"
        for i, (key, item) in enumerate(value.items()):
            if i:
                yield ","
            yield json.dumps(str(key)) + ":"
            yield from payload(item)
        yield "}"
    elif isinstance(value, (Iterator, list)):
        yield "["
        for i, item in enumerate(value):
            if i:
                yield ","
            if isinstance(item, dict) and "text" in item:
                yield from payload(item)
            else:
                yield json.dumps(item, separators=(",", ":"), ensure_ascii=False)
        yield "]"
    else:
        yield json.dumps(value, ensure_ascii=False)


def packed(chunks):
    """One gzip stream. Only the final base64 block may contain padding."""
    compressor = zlib.compressobj(level=3, wbits=31)
    pending = bytearray()
    carry = b""
    for chunk in chunks:
        pending.extend(chunk.encode())
        if len(pending) >= 65536:
            block = carry + compressor.compress(pending)
            pending.clear()
            end = len(block) // 3 * 3
            if end:
                yield base64.b64encode(block[:end]).decode("ascii")
            carry = block[end:]
    yield base64.b64encode(
        carry + compressor.compress(pending) + compressor.flush()
    ).decode("ascii")


def render_explorer(env, doc, page, chapters=()):
    return env.get_template("explorer.html").generate(
        title=doc.roots[0].name,
        data=packed(payload(graph_data(doc, stream=True))),
        documentation=packed(page),
        sections=((key, packed(parts)) for key, parts in chapters),
        # Bundled JS can contain Jinja delimiters. Only insert our static asset as code.
        script=env.loader.get_source(env, "app.js")[0].replace(
            "</script", r"<\/script"
        ),
    )
