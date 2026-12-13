# Publishing schema documentation

JVH can generate one offline HTML file, Markdown, or a searchable static site.
These options reuse JVH's dialect-aware model and reference explanations. They
do not add validation semantics to unknown custom keywords.

## Rich descriptions

`description` supports Markdown headings, links, tables, lists, emphasis and
fenced code. Raw HTML is escaped. Generated HTML is sanitized with an allowlist;
script/event attributes and executable URL schemes are excluded. Markdown
images are omitted; use the configured site logo for branding.

```json
{
  "title": "Invoice",
  "type": "object",
  "description": "## Amounts\n\n| Field | Unit |\n| --- | --- |\n| total | USD |\n\n```json\n{\"total\": 42}\n```",
  "properties": {"total": {"type": "number", "minimum": 0}},
  "required": ["total"],
  "examples": [{"total": 42}, {"total": -1}]
}
```

## Markdown export

```powershell
jvh doc .\schema.json --format markdown -o .\schema.md
jvh doc .\schemas --format markdown -o .\markdown-site
```

Markdown includes stable explicit anchors, schema locations, keyword meanings,
values, references, diagnostics and example statuses. Descriptions are embedded
as sanitized HTML blocks, supported by GitHub and MkDocs configurations allowing
HTML. Viewers that strip HTML will lose that description formatting. Batch
Markdown export creates an HTML index linking the `.md` files; use your Markdown
publisher to turn those files into pages. Graphs/traces require HTML and cannot
be combined with `--format markdown`.

## Batch inputs and multi-page sites

```powershell
jvh doc .\schemas -o .\public
jvh doc '.\schemas\**\*.json' '.\shared\*.yaml' --site -o .\public
jvh doc .\bundle.json --per-resource -o .\public
jvh check-links .\public
```

Folders are searched recursively for `.json`, `.yaml`, and `.yml`. Quote globs so
JVH expands them consistently. All matched files must be schemas; keep publishing
configuration and instance files outside that folder. Paths are sorted and
deduplicated. Output folders inside input folders are excluded from collection.

A page is generated per input schema (and per registered schema). `--per-resource`
instead creates one page per schema resource. Locally registered inputs and
matched schemas resolve references offline. Existing `--register`, `--dialect`,
`--keywords`, `--contexts`, `--auto-contexts`, and `--entry` options still apply.
No remote schema is downloaded. Unresolved/ambiguous references remain visible
as diagnostics; `--strict` stops before writing and exits 3.

The index provides site-wide search across names, descriptions, paths, kinds and
resource identifiers. It displays at most 100 matching links and reports the
full match count. Links between documented reference targets work across pages.
Without JavaScript the schema index and individual documentation remain usable.
Batch publishing excludes the interactive graph/instance trace; use the existing
single-file `--graph` or `--instance` command for those views.

Output names include stable collision-resistant suffixes. Builds stage all
pages, check local links, and replace the output directory only on success.
A failed rebuild preserves the previous site. An existing output directory must
have JVH's `.jvh-site.json` manifest; unrelated files in an owned directory are
preserved. Do not edit generated pages or that manifest. Output cannot contain
an input or configured asset, and symlinked output trees are rejected.

Defaults: `schema-doc.html` for one HTML document, `schema-doc.md` for one Markdown
document, and `schema-docs/` for sites/batches/watch mode.

## Publishing layouts

```powershell
jvh doc .\schema.json --layout reference -o reference.html
jvh doc .\schema.json --layout expanded -o detail.html
jvh doc .\schema.json --layout compact -o compact.html
```

- `reference`: an overview table with field/type/presence/description and links
  to complete explanations.
- `expanded`: full detail, with field cards initially expanded.
- `compact`: smaller spacing and type, with expandable complete explanations.
- Default: the existing expandable-detail layout.

All layouts retain reference explanations and raw schema access.

## Branding and configuration

`publishing.json`:

```json
{
  "title": "Acme schema reference",
  "layout": "reference",
  "accent": "#225544",
  "logo": "assets/logo.png",
  "navigation": [{"label": "Project", "url": "https://example.com"}],
  "footer": "Acme · Schema documentation",
  "custom_css": "assets/docs.css"
}
```

```powershell
jvh doc .\schemas --config .\publishing.json -o .\public
```

Asset paths are relative to the config file. PNG/JPEG/GIF logos are embedded;
SVG/executable formats are not accepted. Titles, navigation labels and footers
are plain escaped text. Accent is a three- or six-digit hex color. Navigation
accepts local links and HTTP/HTTPS/mailto URLs. In sites, local links must pass
the link checker on every page where they appear. Unknown config fields and
invalid types fail early. `--layout` overrides configuration.

Custom CSS is explicitly supplied presentation code. It cannot contain HTML;
the document CSP blocks remote images, fonts and stylesheets. Keep CSS trusted.
Configuration/CSS are limited to 1 MiB each, logos to 2 MiB. Branding/layouts
primarily style HTML; Markdown uses the configured title and footer.

## Schema-authored example checking

```powershell
jvh doc .\schema.json --check-examples --examples-format yaml -o examples.html
```

Every schema-authored `examples` item is labeled:

- **passing**: the example passed that schema node's supported assertions.
- **failing**: an assertion failed; its validation message is shown.
- **unchecked**: checking was not requested or cannot be completed reliably.

Checks are local to the node that declares the examples, not a promise that a
partial value passes the root schema. They use the declared dialect and the
local resource registry. They do not enforce `format` or `content*` annotations.
Unknown custom semantics, unknown dialects, schema diagnostics, invalid schemas
or context-dependent dynamic/recursive scope produce an explicit unchecked
result. No custom assertion plugin executes. Standard existing instance tracing
remains available for explicit entry/instance validation.

Example status does not change the documentation command's success exit code;
these are documentation annotations, not a replacement for your validation CI.
Keep untrusted expensive regex/validation workloads out of this optional check.

## YAML schemas and examples

YAML files use `.yaml` or `.yml`. They share schema discovery, references and
rendering with JSON inputs; `--register URI=PATH` also accepts YAML. Numeric
scalars preserve decimal precision. Date-looking scalars remain strings, and
booleans use `true`/`false` rather than YAML 1.1 `yes`/`no`.

Only JSON-compatible values with string object keys are accepted. Duplicate
keys, aliases (including recursive aliases), sets, non-finite numbers and unsafe
Python tags are rejected. Expand YAML aliases explicitly. The graph's source
pane displays normalized JSON, not the original YAML syntax. YAML retains the
safe reader's recursion constraints even with `--unlimited`.

`--examples-format yaml` changes example presentation only. Other schema values
and raw schema panels continue to use JSON. Input format does not select schema
dialect; use `$schema` or `--dialect` as usual.

## Print / PDF

Use the browser's Print / Save as PDF command. Print CSS hides navigation,
removes dark fills and clipping, wraps code, and repeats table headers. Before
printing, all collapsed details are opened; their previous state is restored
after printing. Pagination is browser-controlled, not a separate PDF backend.

## Reproducible builds and GitHub Pages

```powershell
python -m pip install -c requirements-publishing.txt '.[test]'
python -m pytest -q
jvh doc .\examples\catalog.schema.json --site --per-resource -o .\public
jvh check-links .\public
```

The constraints file pins publishing dependencies for Python 3.12. Generated
output contains no build timestamps and input ordering is stable. Repeating a
build with the same input paths, content, options, Python and dependency versions
produces identical bytes. Absolute source/retrieval paths are provenance, so
moving the checkout can change output/identifiers for schemas without `$id`.

`.github/workflows/pages.yml` runs manually through **Actions → Publish schema
documentation → Run workflow**. It tests, generates a sample site, checks links,
uploads an artifact and deploys through GitHub Pages. First select **GitHub
Actions** as the repository's Pages source; change its input/output command for
your schemas. Deployment needs repository Pages permissions. Build jobs only
read contents; the deployment job alone has Pages write and OIDC permissions.
No workflow runs or deploys merely because you install JVH.

`jvh check-links DIRECTORY` verifies local HTML/Markdown destinations, fragments,
and duplicate IDs, skipping links in fenced Markdown examples. It intentionally
does not fetch/check external URLs. Site builds run it before publication.

## Watch mode / local preview

```powershell
jvh doc .\schemas --watch --port 8000 -o .\preview --open
```

The preview binds only `127.0.0.1`, polls input contents, registered schemas,
configuration and configured assets, and rebuilds after changes. It notices
added/deleted matching schema files. Successful rebuilds notify open browser
pages to reload. Bad edits print an error and keep the last good site. Fixing the
input recovers on the next poll. Ctrl+C stops the server and watcher. Published
files contain no live-reload script; it is injected only by the local server.
Use `--port 0` to choose an available port. Watch mode publishes documentation,
not interactive graph/trace views.

## Developer verification

```powershell
python -m pip install build playwright
python scripts/check_publishing_wheel.py
python -m playwright install chromium
python scripts/check_publishing_browser.py
# Or use an existing Chromium-family binary:
python scripts/check_publishing_browser.py --browser /path/to/chromium
```

The optional browser check exercises safe descriptions, reference tables, branding,
example labels, local/site search, cross-version links, print/PDF and live reload.
The wheel check builds and installs into a fresh virtual environment outside the
source tree, then verifies packaged assets, YAML, HTML and Markdown commands.

## Version navigation

```powershell
jvh doc .\schemas\v1 --version 1.0 -o .\public
jvh doc .\schemas\v2 --version 2.0 -o .\public
```

Each version goes into `v-LABEL/`. The root index lists versions and searches
across them. Navigation is updated on all generated HTML pages, including
previous versions, and identifies the current version. Rebuilding one version
replaces its files while preserving the others. Version labels are displayed
verbatim, sorted lexically, and limited to 80 safe letters/digits/dots/hyphens/
underscores. Traversal labels are rejected. Always supply `--version` when
updating an existing versioned site; an unversioned build cannot erase it.
