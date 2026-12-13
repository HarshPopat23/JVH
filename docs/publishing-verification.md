# Publishing verification

The acceptance plan was written before implementation. Each feature was
implemented and its focused tests run before moving to the next feature.

| Check | Local result |
| --- | --- |
| Safe Markdown descriptions, including unsafe HTML/links | Passed |
| Markdown CLI output and input overwrite protection | Passed |
| Folder/glob collection, name collisions, staged rebuilds | Passed |
| Reference, expanded and compact layouts retain detail | Passed |
| Branding, config validation, CSS breakout rejection | Passed |
| Passing/failing/unchecked examples; refs and invalid schemas | Passed |
| YAML input, graph integration, decimal fidelity, unsafe/duplicate/alias rejection | Passed |
| Per-resource pages, cross-page references, offline search index | Passed |
| Print CSS and detail expansion/restoration code | Passed (structural checks) |
| Deterministic repeated builds and link-checker negative controls | Passed |
| Watch rebuild, error recovery, HTTP revision endpoint and cleanup | Passed |
| Version preservation, labels, navigation and traversal rejection | Passed |
| Complete Python regression suite | 193 passed (20 publishing cases) |
| Existing frontend graph tests | Passed |
| Fresh wheel installation outside the checkout | Passed |
| Changed Python code lint/format | Passed |
| Browser rendering, PDF export and actual browser refresh | Blocked locally; automated runner included |

The local Python run used Python 3.12 on Linux. A third-party pytest plugin emits
a deprecation warning; no project tests fail. The isolated wheel check verifies
that templates and JavaScript are packaged, then exercises YAML, HTML, Markdown
and link checking through the installed package.

Browser verification could not run locally: the existing Chromium launcher has
no binary, Playwright's browser download returned HTTP 403, and a separately
obtained Chrome binary was unable to create its process-singleton socket
(`Operation not permitted`). This is not recorded as a browser pass. The optional
`scripts/check_publishing_browser.py` check and the `browser-and-package` CI job
exercise rendering, safe descriptions, branding, search, version navigation,
print/PDF, and browser refresh on a normal runner.

The acceptance ledger has **16 met gates and one explicit blocked handoff** for
that browser check. GitHub Actions adds Linux Python 3.11/3.12 and Windows Python
3.12 regressions; their outcomes must be read from the PR checks, not inferred
from this local report. GitHub Pages deployment was not started.

Reproduction instructions and the documented behavior boundaries are in
[publishing.md](publishing.md). Example checking is intentionally conservative;
custom assertions and context-dependent dynamic references can be unchecked.
