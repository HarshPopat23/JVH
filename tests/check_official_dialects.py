import json, tempfile, sys, subprocess
from pathlib import Path
from jvh import build_document, Options
from jvh.explain import D3, D4, D6, D7, D19, D20

suite_root = Path(sys.argv[1]).resolve()
revision = "c03f61e290a7f2d36f31ec16d2570c391c594797"
assert (
    subprocess.check_output(
        ["git", "-C", str(suite_root), "rev-parse", "HEAD"], text=True
    ).strip()
    == revision
)
root = suite_root / "validation/tests"
dialects = [("3", D3), ("4", D4), ("6", D6), ("7", D7), ("2019", D19), ("2020", D20)]


def compatible(c, d):
    if not c:
        return True
    valid = True
    for x in c.split(","):
        op = "<=" if x.startswith("<=") else "=" if x.startswith("=") else ""
        version = int(x.removeprefix(op))
        valid = (
            int(d) <= version
            if op == "<="
            else int(d) == version if op == "=" else int(d) >= version
        )
        if int(d) <= version:
            break
    return valid


names = [
    "type",
    "properties",
    "items",
    "additionalItems",
    "additionalProperties",
    "dependencies",
    "required",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "enum",
    "const",
    "allOf",
    "anyOf",
    "oneOf",
    "not",
    "if-then-else",
    "contains",
    "minContains",
    "maxContains",
    "prefixItems",
    "dependentSchemas",
    "dependentRequired",
    "unevaluatedProperties",
    "unevaluatedItems",
    "dynamicRef",
    "recursiveRef",
    "extends",
    "disallow",
    "divisibleBy",
]
fail = []
total = 0
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    s = tmp / "s.json"
    i = tmp / "i.json"
    for file in sorted(root.glob("*.json")):
        if file.stem not in names:
            continue
        suite = json.loads(file.read_text())
        for case in suite["tests"]:
            for num, uri in dialects:
                if not compatible(case.get("compatibility", ""), num):
                    continue
                schema = case["schema"]
                if isinstance(schema, dict):
                    schema = {"$schema": uri, **schema}
                registrations = []
                for j, (ref, resource) in enumerate(
                    case.get("externalSchemas", {}).items()
                ):
                    p = tmp / f"ref{j}.json"
                    if isinstance(resource, dict):
                        resource = {"$schema": uri, **resource}
                    p.write_text(json.dumps(resource))
                    registrations.append((ref, p))
                s.write_text(json.dumps(schema))
                for test in case["tests"]:
                    i.write_text(json.dumps(test["data"]))
                    try:
                        doc = build_document(
                            s,
                            options=Options(
                                dialect=uri, instance=i, register=registrations
                            ),
                        )
                        actual = doc.trace.valid
                        if actual != test["valid"]:
                            raise AssertionError(f"{actual} != {test['valid']}")
                    except Exception as e:
                        fail.append(
                            [
                                num,
                                file.name,
                                case["description"],
                                test["description"],
                                str(e)[:190],
                            ]
                        )
                    total += 1
print("TOTAL", total, "FAILURES", len(fail))

for f in fail[:25]:
    print(f)

assert not fail, fail[:5]
