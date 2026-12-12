"""Compact, self-contained transport for the optional browser explorer."""

import base64
import gzip
import json
import re

import simplejson

from .explain import escape, group_meaning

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
                visit(pointer + "/" + escape(json.loads(key)), take())
        elif token == "[":
            i = 0
            while (item := take()) != "]":
                visit(f"{pointer}/{i}", item)
                i += 1
        if pointer in pointers:
            spans[pointer] = (start, line)

    visit("", take())
    return spans


def trace_data(doc, ids):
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
        "valid": trace.valid,
        "steps": [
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
        ],
    }


def graph_data(doc):
    ids = {node: i for i, node in enumerate(doc.nodes)}
    files = []
    positions = {}
    for root in doc.roots:
        text = doc.source_text[root.source].replace("\r\n", "\n").replace("\r", "\n")
        pointers = {node.pointer for node in doc.nodes if node.source == root.source}
        positions[root.source] = len(files), locations(text, pointers)
        files.append({"name": root.name, "text": text.split("\n"), "root": ids[root]})

    records = []
    for node in doc.nodes:
        file, spans = positions[node.source]
        records.append(
            {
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
                        simplejson.dumps(n.value, ensure_ascii=False),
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
        )
    auto = doc.discovery
    return {
        "nodes": records,
        "trace": trace_data(doc, ids) if doc.trace else None,
        "files": files,
        "diagnostics": doc.diagnostics,
        "complete": auto.complete if auto else None,
        "sites": auto.sites if auto else 0,
        "routes": [
            [
                r.previous.number if r.previous else 0,
                ids.get(r.source),
                r.keyword,
                ids[r.target],
                r.scope,
            ]
            for r in auto.routes
        ]
        if auto
        else [],
        "scopes": {
            k: [[name, ids.get(binding)] for name, binding in scope.items()]
            for k, scope in auto.scopes.items()
        }
        if auto
        else {},
    }


def packed(text):
    return base64.b64encode(
        gzip.compress(text.encode(), compresslevel=3, mtime=0)
    ).decode("ascii")


def render_explorer(env, doc, page):
    payload = json.dumps(graph_data(doc), separators=(",", ":"), ensure_ascii=False)
    return env.get_template("explorer.html").render(
        title=doc.roots[0].name,
        data=packed(payload),
        documentation=packed(page),
        # Bundled JS can contain Jinja delimiters. Only insert our static asset as code.
        script=env.loader.get_source(env, "app.js")[0].replace(
            "</script", r"<\/script"
        ),
    )
