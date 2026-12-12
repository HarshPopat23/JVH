# JVH explorer

## Design

The interaction model draws on [IOFlux Studio's JSON Schema viewer](https://github.com/ioflux-org/studio-json-schema/tree/cde8bd605413a897a920980359e755b64d57641a).
That revision links source ranges to a graph built from a compiled schema
(`MonacoEditor.tsx`, `processAST.ts`). Its graph view lays out nodes with
Dagre and then checks pairs of boxes for collisions (`GraphView.tsx`,
`resolveCollisions.ts`). A single all-pairs pass over JVH's 30,115 schema
nodes would involve 453,441,555 pairs.

JVH uses its own resolved schema model and discovery results. It does not need
an editor, live validator or network connection. The viewer is read-only.

- Python packages the graph, original source lines and existing documentation
  in compressed sections. The documentation loads on first use.
  With `--unlimited`, `chapters.ts` searches the shared graph index and loads
  256 linked cards at a time. Raw resource JSON is inflated as text on first
  expansion. Source ranges use 500,000 lines per scroll container to keep
  line numbers reachable within browser height limits.
- `tree.ts` groups wide branches, uses reference shortcuts and finds possible
  cycles with strongly connected components. These include possible dynamic
  targets across contexts. A cycle marker does not predict instance evaluation.
- `layout.ts` runs in a worker. It caches subtree heights and places expanded
  branches without measuring DOM elements or checking pairs of boxes.
- `board.ts` and `surface.ts` draw visible cards and arrows, omit text at
  overview zoom and provide a minimap. Labels and buttons remain DOM controls
  at reading zoom. The browser holds the full graph index in memory.
- `app.tsx` owns selection, active scope and pane visibility. `workspace.ts`
  indexes nodes, resources and searchable text once. Each scope view
  reconstructs one path from shared prefixes. Applicator steps within
  a resource are implicit. Only the Python resolver chooses targets.

## TypeScript interface

Studio uses React state to connect its editor, graph and details popup.
JVH uses the following component boundaries in `frontend/components`.

| Component | Responsibility |
| --- | --- |
| `NavigationBar.tsx` | Views, fullscreen, theme and search with forward and backward navigation. |
| `SourcePane.tsx` | Resizable, syntax-highlighted JSON with line numbers. Only visible lines and a small buffer mount. A line links to its innermost schema. When sibling schemas share a line, the last one in document order wins. Use search to select an exact path. |
| `GraphView.tsx` | Resource and context selectors, controls and stable canvas layers. The renderer draws directly while panning, outside React's render cycle. PNG export uses the visible viewport to bound memory use. |
| `NodeDetails.tsx` | Reference decisions, ordered paths, keyword explanations, parent and child navigation. |
| `TraceView.tsx` | Paged execution visits, filters and links to the selected schema or its equivalent discovered scope. The browser displays the evaluation recorded by Python. |
| `Documentation.tsx` | Loads the original HTML on demand and keeps links and search inside its frame. |
| `CopyButton.tsx` | Copy the file or schema URI through the browser clipboard API. |

The standalone documentation uses `search.ts` and keeps the original
serverless HTML template so the document can still be read without JavaScript.
The interactive HTML template is a mount point plus the embedded payload,
stylesheet and bundles. JSX handles text escaping for schema values.

## Rebuild the bundled scripts

From this directory, with Node.js 18+ and npm installed, run the following.

```sh
npm ci
npm run build
```

Commit the TypeScript sources and all three generated files in
`src/jvh/assets` (`app.js`, `layout.js` and `search.js`). The build includes
React and icon licenses in the explorer bundle. Python installations use
the bundled scripts.

## Optional browser check

Run from the repository root with JVH installed. Playwright is a development
tool. The browser runs offline during the check.

```sh
python -m pip install playwright
python -m playwright install chromium
python -m jvh doc stress/large.schema.json --all --strict -o schema-doc.html
python frontend/smoke.py schema-doc.html
```

Pass `--chromium PATH` to use an installed Chromium executable. The script
checks WebGL 2 and the 2D fallback, resizing, PNG download, mobile layout,
bidirectional source navigation, cycle markers,
six contexts, four targets and the embedded documentation. It reports time
to first visible cards and a 60-frame keyboard pan on the initial graph.
Timings depend on the machine and browser. The test does not expand every
branch at once.
