"""Run with the installed JVH package. No additional dependencies."""

import json
from pathlib import Path

from jvh import Options, build_document

folder = Path(__file__).resolve().parent
document = build_document(
    folder / "workflow.schema.json",
    options=Options(contexts=folder / "workflow.contexts.json"),
)
if document.diagnostics:
    raise SystemExit("\n".join(document.diagnostics))

references = [r for node in document.nodes for r in node.refs]
dynamic = [r for r in references if r.key == "$dynamicRef"]
contexts = [c for node in document.nodes for c in node.contexts]
checks = {
    "Schema nodes": (len(document.nodes), 3894),
    "Resources": (len(document.resources), 58),
    "Dynamic anchors": (
        sum(
            isinstance(n.value, dict) and "$dynamicAnchor" in n.value
            for n in document.nodes
        ),
        93,
    ),
    "Static references": (len(references) - len(dynamic), 237),
    "Dynamic reference sites": (len(dynamic), 2152),
    "Eligible for rebinding": (sum(bool(r.dynamic) for r in dynamic), 2048),
    "Unresolved initial targets": (sum(r.initial is None for r in references), 0),
    "Context paths": (len(contexts), 64),
}
for label, (actual, expected) in checks.items():
    if actual != expected:
        raise SystemExit(f"{label} expected {expected}, got {actual}")
    print(f"{label}  {actual}")

expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
targets = {c.label: c.selected.uri + "#" + c.selected.relative for c in contexts}
if len(targets) != 64 or len(expected) != 64:
    raise SystemExit("Context count or uniqueness check failed")
for case in expected:
    actual = targets.get(case["label"])
    if actual != case["target"]:
        raise SystemExit(f"{case['label']} expected {case['target']}, got {actual}")
    if case["label"].endswith("intake · owner"):
        print(case["label"], "->", actual)
print("PASS  All 64 context targets match.")
