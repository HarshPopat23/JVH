"""Build a multi-entry workflow graph from the checked-in 52-stage example."""

import json
from copy import deepcopy
from pathlib import Path

BASE = "https://jvh.example/workflow/"
DOMAINS = (
    "orders",
    "stock",
    "billing",
    "support",
    "shipping",
    "returns",
    "reports",
    "catalog",
)
ZONES = ("east", "west")


def generate(domains=DOMAINS):
    source = Path(__file__).with_name("workflow.schema.json")
    original = json.loads(source.read_text(encoding="utf-8"))
    templates = original["$defs"]
    defs = {k: v for k, v in templates.items() if not k.startswith("stage-")}
    root = {
        "$schema": original["$schema"],
        "$id": BASE + "enterprise",
        "title": "Multi-region workflow",
        "description": "Compare the actor and region contracts across four profiles and two routing zones.",
        "type": "object",
        "properties": {
            "base": {"$ref": "pipeline"},
            **{
                name: {"$ref": "profiles/" + name}
                for name in ("audit", "strict", "locked")
            },
        },
        "minProperties": 1,
        "additionalProperties": False,
        "$defs": defs,
    }
    pipeline = defs["pipeline"]
    kinds = [branch["$ref"].split("/")[-1] for branch in pipeline["oneOf"]]
    pipeline["oneOf"] = [{"$ref": "zones/" + name} for name in ZONES]
    # The shared pipeline wins over per-stage recursion except in locked mode.
    pipeline["$dynamicAnchor"] = "step"
    for name in ZONES:
        defs[name] = {
            "$id": BASE + "zones/" + name,
            "oneOf": [],
            "$defs": {
                "region": {
                    "$dynamicAnchor": "region",
                    "$ref": BASE + "core#/$defs/region",
                    "properties": {"code": {"pattern": f"-{name}-"}},
                }
            },
        }

    stages = [(domain, kind) for domain in domains for kind in kinds]
    names = [f"{domain}-{kind}" for domain, kind in stages]
    for i, (_, kind) in enumerate(stages):
        name = names[i]
        zone = ZONES[i % len(ZONES)]
        defs[zone]["oneOf"].append({"$ref": "../stages/" + name})
        stage = deepcopy(templates["stage-" + kind])
        stage["$id"] = BASE + "stages/" + name
        stage["title"] = name.replace("-", " ").title()
        props = stage["properties"]
        props["kind"]["const"] = name
        # The ring crosses zones. Recovery skips into a different domain.
        nxt = names[(i + 1) % len(names)]
        recovery = names[(i + len(kinds) + 7) % len(names)]
        props["next"]["$ref"] = nxt
        props["recovery"]["$ref"] = recovery
        stage["description"] = f"Continue with {nxt} or recover through {recovery}."
        defs["stage-" + name] = stage
    return root


if __name__ == "__main__":
    output = Path(__file__).with_name("large.schema.json")
    data = json.dumps(generate(), indent=2) + "\n"
    output.write_text(data, encoding="utf-8", newline="\n")
    print(f"{output} ({len(data.splitlines()):,} lines)")
