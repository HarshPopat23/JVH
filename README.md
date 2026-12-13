# JVH

Turn local JSON/YAML Schemas into searchable HTML, Markdown or a static documentation site. JVH runs on Python 3.11+
and opens the result directly from disk. It needs no server, CDN or network
access to build or view documentation.

See [publishing documentation](docs/publishing.md) for batch inputs, safe Markdown
descriptions/export, layouts, branding, example checking, YAML, multi-page sites,
print/PDF styles, GitHub Pages automation, live preview and version navigation.

## Quick start

Run in a virtual environment from the project directory. Install the source
with `python -m pip install -e .` or install a built wheel with
`python -m pip install path/to/jvh-0.2.0-py3-none-any.whl`.

**PowerShell**

```powershell
jvh doc .\examples\catalog.schema.json -o .\schema-doc.html --open
python -m jvh doc .\examples\catalog.schema.json -o ".\catalog docs.html"
```

**POSIX**

```sh
jvh doc examples/catalog.schema.json -o schema-doc.html --open
python -m jvh doc examples/catalog.schema.json -o "catalog docs.html"
```

Use **/** to search names, paths, descriptions, types, keywords and reference
text. Enter jumps to the first result. Escape clears the search. The outline,
expandable sections, reference links and raw JSON work without JavaScript.

| Option | Behavior |
| --- | --- |
| `-o`, `--output PATH` | Writes `schema-doc.html` in the current directory by default. Prints the absolute output path. Existing output is replaced after a successful render. Input aliases, including hard links, are protected. |
| `--open` | Opens a file URI after writing. Browser failure leaves the file in place and reports its path. |
| `--dialect VALUE` | Fallback for undeclared files. Use `0`, `1`, `2`, `3`, `4`, `6`, `7`, `2019-09`, `2020-12` (default), or a dialect URI. Declared dialects take priority. |
| `--register URI=PATH` | Repeat to supply local files, including metaschemas. Quote the whole argument if it contains spaces. Use an absolute retrieval URI without a fragment. |
| `--keywords PATH` | JSON object mapping custom names to plain descriptions, e.g. `{"x-owner":"Team responsible for this field."}`. No imported code or custom assertion evaluation. |
| `--graph`, `--all` | Open the interactive graph with Documentation and Dynamic scope tabs. Both flags produce the same offline HTML. |
| `--instance PATH` | Evaluate a JSON instance against one entry in its declared dialect and open the explorer on the execution trace. Implies `--graph`. |
| `--auto-contexts` | Discover recursive scopes in 2019-09 and dynamic scopes in 2020-12. |
| `--entry URI` | Choose a resource as a starting point. Repeat for multiple entries. Implies automatic discovery. |
| `--contexts PATH` | Show verified paths to particular 2019-09 recursive or 2020-12 dynamic reference sites. |
| `--unlimited` | Remove JVH complexity budgets for trusted inputs. See [large schemas](#very-large-or-deeply-nested-schemas). |
| `--strict` | Any diagnostic suppresses both writing and opening, preserving any previous output. |

Exit **0** means the page was written, including partial results and browser
warnings. **1** means the instance failed validation and the HTML trace was written. **2** indicates usage, input, limit or file errors. **3** means strict
mode stopped on a diagnostic. Diagnostics include unresolved or ambiguous
references, unknown dialects, unsupported required vocabularies and disconnected contexts. A display-only keyword by itself
does not trigger strict mode. Ordinary documentation performs structural checks. Instance tracing also checks the applicable metaschema.

An object containing only unfamiliar keys may be data. JVH warns when it sees
no familiar schema keywords or extension prefixes. Pass the schema describing
the data, or set `--dialect` explicitly to confirm an extension-only schema.
Empty schemas and booleans work directly.

## Explore a schema visually

The default command still produces the standalone documentation above.
Add `--graph` (or `--all`) for an interactive viewer. Python callers can set
`Options(graph=True)`. This also enables automatic context discovery for
Draft 2019-09 and 2020-12 inputs. No contexts file is needed.

```powershell
python -m jvh doc .\stress\large.schema.json --all --strict -o .\schema-doc.html --open
```

The graph opens with the source pane collapsed. Use **Show source** to reveal it.
Cards show a preview of keyword values with borders colored by schema type.
Click a card for its full details. Both themes and PNG export are available.

1. In **Graph**, use **+** on a card to expand it. Click a field to inspect
   its constraints, keyword explanations and source lines. A reference arrow
   ends at a shortcut to its initial target. Follow it to jump there. Dashed
   arrows mark potential cycles in the combined reference graph.
2. Press **/** and search for `stage-orders-intake.owner`. Use the arrow keys
   to choose a match and Enter to reveal it. Press Enter again for the next
   result or Shift+Enter for the previous one. The JSON pane follows the
   selection and highlights lines 2056–2059. Click line 2061 to jump to
   `version`, then click line 2057 to return to `owner` and open **Inspector**.
   Drag the divider to resize the pane, or use the left and right arrow keys
   while the divider has focus.
3. Click **Explore 6 contexts**. In **Dynamic scope**, switch paths to compare
   the selected target, active bindings and ordered steps. The owner can resolve
   to core, audit, strict or locked. A plain anchor such as the one at
   `stage-orders-intake.version` stays fixed. The tab is disabled when no
   reachable dynamic reference has a resolved context.
4. Drag empty space or use the arrow keys to pan. Zoom with the wheel or
   **+** and **−** controls. Use the minimap to move around, **Fit** for an
   overview and **Root** to reset. Click **View docs** to open the selected
   field in the original documentation. Its first load can take longer on
   large schemas.
5. Use **Export** to save the visible graph as a PNG. Fit the graph first
   to include all expanded branches. Toggle fullscreen or switch themes in
   the top bar. On small screens, the source pane sits below the graph.

The source is read-only. To change the schema, edit the input file and rerun
the command. Installing JVH from Python requires no Node.js setup.

The explorer needs JavaScript, Web Workers and `DecompressionStream` in a
modern browser. It uses WebGL 2 with a Canvas 2D fallback. All schema files,
source lines and documentation are embedded in the output. Review the file
before sharing. The same input and discovery limits apply to both formats.

## Very large or deeply nested schemas

Use `--unlimited` only with trusted local files. This example opens the trace,
graph, dynamic scopes and documentation together. It needs no contexts file.

```powershell
python -m jvh doc .\stress\large.schema.json --unlimited --instance .\stress\large.valid.json --strict -o .\scale.html --open
```

For a schema alone, replace `--instance .\stress\large.valid.json` with
`--graph`. The Python equivalent is `Options(graph=True, unlimited=True)`.
The flag applies to one build. It removes JVH's file, nesting, keyword,
resource, registration, node, location, explanation, manual path, discovery
and trace budgets, including the coefficient limit. Existing commands keep
their default budgets.

JSON parsing, schema traversal and evaluation use explicit stacks in this
mode. The CLI writes the report incrementally. Documentation links to each
child card, and the explorer loads groups of cards and raw resources on
demand. Use the **Source line range** selector for files over 500,000 lines.
Selecting a node jumps to its range automatically.

Memory, CPU time, disk space, numeric representation and browser capacity
still apply. The index, reachable states and trace live in memory. Long
pointers can take quadratic space with depth and independent dynamic bindings
can produce exponentially many states. The browser must decode the graph.
For analysis without HTML, call `build_document` with
`Options(unlimited=True, auto_contexts=True)` and inspect `doc.discovery`.
Use the [million-line stress check](stress/README.md#million-line-stress-check)
to measure your machine.

Unique keys, UTF-8, offline resolution, dialect support, regex timeouts,
non-progressing cycle detection, strict diagnostics and input protection
still apply. An invalid instance produces an inspectable trace and exit 1.

## Trace an instance

Run these commands from the repository root. Each creates a single offline
HTML file with Trace, Graph, Dynamic scope and Documentation. The examples
use the same 114,778-line schema and need no contexts file.

```powershell
python -m jvh doc .\stress\large.schema.json --instance .\stress\large.valid.json --strict -o .\valid-trace.html --open
python -m jvh doc .\stress\large.schema.json --instance .\stress\large.invalid.json --strict -o .\invalid-trace.html --open
```

- **Dynamic references** shows each actual lookup, including repeated visits.
  Search for `/locked/owner`. The initial actor in `core` is overridden by
  the actor in `profiles/locked`. **Compare scopes** opens the equivalent
  discovered scope. **Execution path** shows the exact sequence of visits.
- **Decisions** shows conditional choices, matching alternatives and
  `contains` counts. In the valid example, `/audit` takes `then` and
  `/base` takes `else`.
- **Failed visits** includes rejected alternatives and failed conditions.
  These can occur in a valid run. Use the overall verdict at the top. In
  the invalid example, click **Failed child** to see the `const` failure
  at `/locked/owner/verified`. The CLI writes the report and exits with
  code 1 even with `--strict`.
- **All visits** lists schema evaluations in entry order. Select a visit to
  see its local result, its parent chain and its source lines. **View in
  graph** opens the corresponding schema node.

JVH starts at the root or one explicit `--entry`. The trace records JVH's
evaluation order. It checks local assertions and object fields before
following references, stops a failing schema at its first failed keyword,
and checks every branch of a reached `allOf`, `anyOf` or `oneOf`. Other
validators may use a different order. Only the applicable conditional arm
runs. Successful evaluations supply annotations for the unevaluated rules.

The trace contains the instance filename and escaped JSON Pointer paths,
which can expose property names. JVH does not embed the instance document.
Registered schemas and their source text remain embedded.

Tracing requires a complete graph in the recognized dialects. Custom dialects, missing
references and cycles without progress stop the build. Format and content
are annotations. The 2020-12 interpreter uses Python's `regex` engine with a one-second
timeout per match. Historical validator visits delegate pattern assertions to
python-jsonschema and its regular-expression behavior. Its syntax can differ from ECMAScript. Default limits include
250,000 visits, 160 active visits, 32 Mi characters of instance pointers and
4,300 digits per `multipleOf` coefficient. Use `--unlimited` to lift these budgets. An incomplete evaluation fails without replacing the output.

```python
from jvh import Options, build_document

doc = build_document(
    "stress/large.schema.json",
    options=Options(instance="stress/large.valid.json"),
)
print(doc.trace.valid)
for step in doc.trace.steps:
    if step.via == "$dynamicRef":
        print(step.pointer, step.node.uri, step.node.relative, step.valid)
```

Each step has a zero-based `parent` index or `None` at the root. Its `scope`
indexes `doc.trace.scopes`. Use the parent step's scope for the bindings
in effect immediately before a reference lookup.

## Discover dynamic contexts

Run the large example from the repository root with JVH installed.

```powershell
python -m jvh doc .\stress\large.schema.json --auto-contexts --strict -o .\schema-doc.html --open
```

Search for `stage-orders-intake.owner`, expand **6 discovered contexts** and
follow a path link to inspect its incoming reference and active scope. Four
contracts can supply the owner. Several paths select the same contract.

JVH starts at the input root. To compare two independent entries, name them
explicitly. Registering a file only makes it available for resolution.

```sh
jvh doc examples/tree.json --register https://example.com/strict-tree=examples/strict-tree.json --entry https://example.com/tree --entry https://example.com/strict-tree --strict --open
```

The search follows schema applicators, ordinary references and the selected
targets of dynamic references. It enters embedded resources, skips unused
definitions, and keeps the outermost binding of each referenced dynamic name.
A plain anchor or pointer keeps its initial target. A cycle ends when the same
entry, node and effective bindings recur. The report retains one representative
path per distinct state. This covers possible paths in the supported schema
graph. It does not decide which branches are feasible for an instance or
enumerate repeated walks around a cycle.

Discovery is opt-in and works without a JSON sidecar. JVH marks the search
incomplete on diagnostics, unsupported resource transitions or exhaustion of
the default 1,000,000-state or 1,000,000 stored-binding budgets. In that case the
default report still shows the results found so far. Use `--strict` to
suppress partial output and exit with code 3.

In Python, pass `Options(auto_contexts=True)` or `Options(entries=[...])`.
Check `document.discovery.complete` and iterate `ref.selections`. Each choice
contains a `selected` node and a `route`. Follow `route.previous` for earlier
hops and use `document.discovery.scopes[route.scope]` for its active bindings.

## Demonstrate a supplied reference path

```sh
jvh doc examples/tree.json --register https://example.com/strict-tree=examples/strict-tree.json --contexts examples/contexts.json -o tree.html --open
```

Open **children → items**. The initial target of `#node` is the base tree.
The two paths in [contexts.json](examples/contexts.json) demonstrate why
the same occurrence can select different schemas.

| Entry | Verified resource chain | Selected target | Offline test with `{"children":[{"typo":1}]}` |
| --- | --- | --- | --- |
| Base | tree | `https://example.com/tree#` | Accepted |
| Strict | strict-tree → tree | `https://example.com/strict-tree#` | Rejected at `children[0]` by `unevaluatedProperties` |

The sidecar is an array. Each entry has a `label`, an `entry` resource URI,
ordered `steps` pointing to **$ref keywords**, and a `target` pointing to a
**$dynamicRef keyword**. Coordinates are absolute URIs with JSON Pointer fragments.

```json
[
  {
    "label": "Strict",
    "entry": "https://example.com/strict-tree",
    "steps": ["https://example.com/strict-tree#/$ref"],
    "target": "https://example.com/tree#/properties/children/items/$dynamicRef"
  }
]
```

JVH verifies each site is reachable by descending from the previous target
within the current resource. A jump into a definition requires a reference.
Steps can cross resources via explicit static references. JVH passes the
verified chain and named anchors to an offline `referencing.Registry` resolver.
Only an initial dynamic anchor can rebind. A plain anchor or pointer stays
fixed. The graph alone labels potential rebinding as context dependent.
These paths demonstrate scope without claiming that a particular instance
takes a branch.

## Coverage

| Scope | Tested explanations and limitations |
| --- | --- |
| Draft 7, 2019-09 and 2020-12 | Boolean schemas, local required status, type unions, string and numeric constraints, object and array bounds, patterns, additional properties, contains, compositions, conditionals, examples, defaults, enum, read/write annotations. Parent and branch constraints stay separate. |
| Drafts 0 and 1 | Core documentation and graph traversal, optional-by-declaration properties, schema-valued type unions, extends, requires, maxDecimal, legacy identifiers and dot-delimited reference fragments. Historical adapters provide validator visits. |
| Draft 2 | Optional properties, schema-valued type unions, extends, requires, divisibleBy, uniqueItems and slash-delimited references. |
| Draft 3 | Property-level required, disallow, extends, schema-valued type unions and legacy identifiers. |
| Draft 4 | id, boolean exclusive bounds, tuples, dependencies, composition and static references. |
| Draft 6 | $id, numeric exclusive bounds, const, contains and propertyNames. |
| Draft 7 | Tuple `items`, `additionalItems`, `definitions`, `dependencies`, fragment IDs and ignored siblings of `$ref`. |
| Draft 2019-09 | Legacy tuples, `$defs`, anchors, adjacent references, dependent and unevaluated rules, contains bounds, deprecation. Recursive references support initial resolution, automatic scope discovery, supplied paths and validator visits. |
| Draft 2020-12 | `prefixItems` and trailing `items`, dependent and unevaluated rules, contains bounds, automatic dynamic scope discovery, supplied paths and instance tracing. |
| Instance tracing | Drafts 0–7 and 2019-09 record actual validator descent and keyword outcomes. Internal annotation probes are omitted. Draft 2020-12 additionally records explicit branch decisions and evaluated locations. Formats and decoded content remain display-only. |
| Partial support | Local explanations describe rules without computing successful branches, evaluated locations or inferred types. Format and content metadata are displayed without checking or decoding values. |
| Display only | Unknown dialects, unfamiliar keywords and custom vocabularies preserve raw values. JVH keeps example, default and enum payloads as data. An explicit reference may identify a schema inside another container, which is then shown under referenced schemas. |
| Outside scope | Generated examples, Markdown, data-to-schema inference, remote retrieval and custom validators. |

JVH indexes documented schema positions by retrieval URI, local file URI
and canonical identifier. A second registration of one path adds an alias.
References use URI resolution followed by fragment decoding and RFC 6901
pointer handling. Cycles link back to existing cards. The page includes source
paths, raw content and registered resources, so review it before sharing.

## Python API

```python
from pathlib import Path
from jvh import Options, build_document, render_html

document = build_document(
    "examples/tree.json",
    options=Options(
        register=[("https://example.com/strict-tree", "examples/strict-tree.json")],
        contexts="examples/contexts.json",
    ),
)
for message in document.diagnostics:
    print(message)
Path("tree.html").write_text(render_html(document), encoding="utf-8")
```

`Document.roots` lists input documents. `resources` includes nested identifiers.
Each entry in `nodes` has its original `value`, `source`, `pointer`, resource
`uri`, resource-relative `relative` pointer, `declared` and effective `dialect`,
notes, groups and references. The library raises `ValueError` for invalid input
and `OSError` for filesystem errors. Strict mode and output protection belong
to the CLI.

Inputs must be UTF-8 JSON with unique keys, finite numbers and valid Unicode.
Default limits are 8 MiB per file, 32 MiB total, depth 64 (root at zero), 1,023
registrations, 1,024 resources, 65,536 schema nodes, 16,384 keywords per node,
32 Mi characters each for accumulated location and explanation budgets,
and 64 manually supplied contexts with up to 64 steps each.

## Development

See the [stress fixtures](stress/README.md) for manual and automatic context
checks and the [explorer guide](frontend/README.md) for the optional browser
test and frontend build.

```sh
python -m pip install -e ".[test]"
python -m pytest -q
python -m pip wheel . --no-deps --wheel-dir dist
```

The tests run without a browser. They use `jsonschema` with an offline registry
as an independent check of the tree example. Run `python stress/check_trace.py`
to compare large-instance verdicts and replay reference visits offline.

The tree fixtures adapt the JSON Schema Test Suite's
[“strict-tree schema, guards against misspelled properties (2020)” case](https://github.com/json-schema-org/JSON-Schema-Test-Suite/blob/c03f61e290a7f2d36f31ec16d2570c391c594797/validation/tests/dynamicRef.json)
at revision `c03f61e290a7f2d36f31ec16d2570c391c594797`, compatibility `=2020`.
They use explicit dialects, separate files, example.com IDs, titles and the
misspelling `typo`. See the [upstream license](examples/TEST-SUITE-LICENSE.txt)
and the [2020-12 release notes](https://json-schema.org/draft/2020-12/release-notes).


### Verify historical dialects

Every supported dialect feeds both the documentation and Studio graph from the
same schema model. The examples in `examples/dialects/` show each dialect.
Future dialects and custom vocabularies retain the display-only fallback.

Drafts 0–2 use historical core adapters built on Draft 3 primitives. Their
metaschemas validate these core keyword shapes. Hyper-Schema link processing,
custom type names and instance-reference semantics outside the implemented core
remain display-only. These adapters are covered by targeted regression fixtures,
rather than a claim of full historical conformance. Drafts 3–2020-12 also have
a reproducible check against selected official test files:

```sh
python tests/check_official_dialects.py /path/to/JSON-Schema-Test-Suite
```

The reader pins revision `c03f61e290a7f2d36f31ec16d2570c391c594797` and honors
the unified suite compatibility ranges. It checks 31 core keyword files.
Historical behavior was checked against the archived
[Draft 0](https://datatracker.ietf.org/doc/html/draft-zyp-json-schema-00),
[Draft 1](https://datatracker.ietf.org/doc/html/draft-zyp-json-schema-01) and
[Draft 2](https://datatracker.ietf.org/doc/html/draft-zyp-json-schema-02).
