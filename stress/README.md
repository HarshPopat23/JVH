# JVH dynamic reference stress test

With JVH installed, open PowerShell in the repository’s `stress` directory.

```powershell
python -m jvh doc .\workflow.schema.json --contexts .\workflow.contexts.json --strict -o .\workflow.html --open
python .\check.py
```

The first command builds the page. The second uses JVH's Python API to check the reference counts and compare all 64 demonstrated paths with the targets in expected.json. Run the first command without --contexts and its argument to see the static graph alone. All 58 resources are embedded in one Draft 2020-12 schema. The example URIs are local identifiers.

## What to inspect

Press / and search for one of the paths below. Press Enter to jump to its card.

| Search | Expected behavior |
| --- | --- |
| `stage-intake.owner` | The same actor reference selects four different contracts across the pipeline, audit, strict and locked entries. |
| `stage-intake.children` | Open items. The local step anchor normally recurses to intake. The locked profile redirects it to a step that requires a ticket and allows another stage kind. |
| `stage-intake.route` | Locked has no route override, so the strict profile wins. |
| `stage-intake.version` | A plain anchor keeps the same initial target in all four contexts. |
| `stage-intake.teamCode` | An escaped pointer addresses the definition named team/name~id. Its target stays fixed. |
| `stage-reprocess.owner` | A long path follows 49 next references to reach this site. |

The 52 stage resources form a ring through next. Recovery jumps ahead seven stages. Child, parent and fallback schemas recurse through smaller values. The graph contains 2,152 dynamic reference sites, of which 2,048 initially identify dynamic anchors. The other 104 exercise static anchors and JSON Pointer fallback. There are also 237 ordinary references and 93 dynamic anchor declarations.

The 64 paths demonstrate selected traversals. They do not enumerate all paths or simulate instance evaluation. Validating nested data against many oneOf branches may take considerably longer than building documentation.

## Instance samples

The root uses the locked profile. valid.json passes. invalid.json removes the ticket from the first child. Both files are instance data for a Draft 2020-12 validator. Pass workflow.schema.json to JVH. The check script verifies the documentation model only.

## Automatic discovery on 114,778 lines

From the **repository root**, use the installed CLI. This example needs no sidecar.

```powershell
python -m jvh doc .\stress\large.schema.json --auto-contexts --strict -o .\schema-doc.html --open
```

The generated HTML is about 65 MB. Search for `stage-orders-intake.owner` and
expand the possible targets. Six scopes reach that site. The base and audit
profiles each retain two regional bindings. The strict and locked profiles
override region earlier, so their east and west paths converge. The owner
contracts are core, audit, strict and locked.

| Metric | Expected |
| --- | ---: |
| Embedded resources including the root | 424 |
| Schema nodes | 30,115 |
| Distinct reachable states | 180,487 |
| Dynamic reference sites | 17,076 |
| Selections across contexts | 102,456 |

To reproduce the fixture and independently check the selections, install the
test dependencies. The generator expands the original 52 stages across eight
domains, routes them through two zones and connects them in a 416-stage ring.
It reads only `workflow.schema.json`. The check validates the generated schema
against Draft 2020-12, then replays paths with an offline `referencing.Registry`.

```powershell
python -m pip install -e ".[test]"
python .\stress\large.py
python .\stress\check_large.py
```

### Interactive exploration

From the repository root, generate the same 114,778-line example as a single
interactive HTML file with automatic discovery.

```powershell
python -m jvh doc .\stress\large.schema.json --all --strict -o .\schema-doc.html --open
```

Search for `stage-orders-intake.owner` and compare its six paths in **Dynamic
scope**. Search for `stage-orders-intake.next` in **Graph** to follow a cycle.
Run `python stress/check_large.py` to replay all 102,456 selections against
the independent resolver. See the [browser check](../frontend/README.md)
to exercise the UI offline.

### Instance-aware checks

The two `large.*.json` instance samples exercise the enterprise root. The
original `valid.json` and `invalid.json` target the smaller workflow schema.
Run these checks from the repository root.

```powershell
python stress/check_trace.py
python -m jvh doc stress/large.schema.json --instance stress/large.valid.json --strict -o valid-trace.html
python -m jvh doc stress/large.schema.json --instance stress/large.invalid.json --strict -o invalid-trace.html
```

The invalid sample intentionally exits with code 1. Its locked owner has
`verified` set to false. Both reports are usable. The check validates the
two instances separately with a preloaded offline registry and replays each
visited reference from its parent resolver. It checks all four owner targets,
zone binding, nested stage and both conditional arms.

For the optional Playwright check, generate `schema-doc.html` with `--all` as
above and run the following after installing the browser dependencies in the
[explorer guide](../frontend/README.md).

```powershell
python frontend/smoke.py schema-doc.html --traces valid-trace.html invalid-trace.html
```

## Million-line stress check

From the repository root, run `python stress/check_scale.py` for a temporary
run. To keep the generated schemas and offline HTML reports, choose a new
directory and run the following in PowerShell.

```powershell
python .\stress\check_scale.py --keep .\scale-run
Start-Process .\scale-run\scale.html
```

The test exercises three independent cases with `Options(unlimited=True)`.
It uses the original workflow and the valid instance without a contexts file.
The large case needs substantial RAM and generates about 125 MB on disk.

| Case | Expected result |
| --- | --- |
| Nested schema and instance | 2,048 array levels, valid, last pointer preserved |
| Wide instance | 300,002 trace visits, including the root |
| Workflow with 72 domains and 3,744 stages | 1,026,650 lines, 269,731 nodes and 3,752 resources |
| Automatic discovery | 1,618,183 states and 153,524 dynamic sites |
| Offline resolver replay | All 921,144 selections agree |
| Valid instance | 45,067 visits, locked owner resolves to the locked profile |

Search for `stage-domain-63-complete.owner` in Graph or Documentation.
Its source starts at line 1,026,393. With the optional Playwright setup
from the [explorer guide](../frontend/README.md), run
`python frontend/smoke.py scale-run/scale.html --expanded` to check the
trace, source ranges, last stage, documentation search and raw schema.

To run the CLI on the retained schema with a different instance, use
`python -m jvh doc scale-run/expanded.schema.json --unlimited --instance stress/large.invalid.json --strict -o scale-run/invalid.html`.
The invalid example should exit 1.
