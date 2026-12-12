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
