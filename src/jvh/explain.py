"""Keyword meanings and permitted schema positions, independent of HTML."""

from functools import partial

from .model import Note, Reference

D7 = "http://json-schema.org/draft-07/schema"
D19 = "https://json-schema.org/draft/2019-09/schema"
D20 = "https://json-schema.org/draft/2020-12/schema"
DIALECTS = {"7": D7, "draft-07": D7, "2019-09": D19, "2020-12": D20}
LABELS = {D7: "Draft 7", D19: "Draft 2019-09", D20: "Draft 2020-12"}

COMMON = {
    "$id": "Base identifier for references.",
    "$schema": "Declared dialect.",
    "type": "Allowed JSON type or types. Null and an absent field are distinct.",
    "required": "These keys must be present in an object here.",
    "minimum": "Number must be at least this value.",
    "maximum": "Number must be at most this value.",
    "exclusiveMinimum": "Number must be greater than this value.",
    "exclusiveMaximum": "Number must be less than this value.",
    "multipleOf": "Number must be an integer multiple of this value.",
    "minLength": "Minimum string length in Unicode code points.",
    "maxLength": "Maximum string length in Unicode code points.",
    "pattern": "A string must match this regular expression somewhere unless anchored.",
    "minItems": "Minimum array length.",
    "maxItems": "Maximum array length.",
    "uniqueItems": "When true, all array elements must be distinct.",
    "minProperties": "Minimum number of object keys.",
    "maxProperties": "Maximum number of object keys.",
    "const": "Only this value is allowed.",
    "enum": "Enum choices · the value must equal one of these.",
    "examples": "Schema-authored examples · illustrative only. They may fail validation.",
    "default": "Default · metadata only. No value is inserted.",
    "readOnly": "When true, the owning authority manages this value.",
    "writeOnly": "When true, this value is intended for input only.",
    "$comment": "Author comment.",
}
MODERN = {
    "$anchor": "Static named target within this resource.",
    "deprecated": "When true, avoid using this value in new instances.",
    "minContains": "Minimum matches for adjacent contains. Zero permits no matches.",
    "maxContains": "Maximum matches for adjacent contains.",
    "dependentRequired": "When a listed key is present, its associated keys are required.",
}
GROUPS = {
    "properties": "Each present key must satisfy its own schema. Required labels reflect only this object’s required list.",
    "patternProperties": "Every matching key must satisfy each applicable pattern schema.",
    "propertyNames": "Check each object key as a string.",
    "additionalProperties": "Applies only to keys unmatched by properties and patternProperties in this same schema object.",
    "unevaluatedProperties": "Applies to remaining keys after successful evaluations, including applicable adjacent branches and references.",
    "unevaluatedItems": "Applies to remaining array entries after successful evaluations, including applicable branches and references.",
    "allOf": "Every branch must pass. Parent constraints still apply.",
    "anyOf": "At least one branch must pass. Multiple branches may pass.",
    "oneOf": "Exactly one branch must pass. Matching several fails.",
    "not": "The enclosed schema must fail.",
    "if": "The result selects then on success and else on failure. The test alone imposes no requirement.",
    "then": "Applies when the adjacent if passes. Ignored without if.",
    "else": "Applies when the adjacent if fails. Ignored without if.",
    "dependentSchemas": "For each present trigger key, apply its schema to the whole object.",
    "dependencies": "A present key requires its listed peers or applies its schema to the whole object.",
    "prefixItems": "For each position present, apply the corresponding schema in order.",
    "additionalItems": "Applies beyond an adjacent tuple. Ignored without array-valued items.",
    "$defs": "Reusable schemas. Declaring them alone does not constrain instances.",
    "definitions": "Reusable schemas. Declaring them alone does not constrain instances.",
    "contentSchema": "Describes decoded content. JVH does not decode or validate it.",
}


def group_meaning(node, key):
    if key == "items":
        if isinstance(node.value[key], list):
            return "Tuple · match schemas by index for positions present."
        if node.dialect == D20:
            return "Applies after prefixItems, or to every entry without a prefix."
        return "Applies to every array entry."
    if key == "contains":
        if node.dialect == D7:
            return "At least one array entry must match."
        return "At least one entry must match unless minContains changes the minimum. Respect maxContains when present."
    return GROUPS[key]


def escape(token):
    return str(token).replace("~", "~0").replace("/", "~1")


def positions(dialect):
    shape = dict.fromkeys(
        (
            "not",
            "if",
            "then",
            "else",
            "propertyNames",
            "additionalProperties",
            "contains",
            "items",
        ),
        "single",
    )
    shape.update(dict.fromkeys(("allOf", "oneOf", "anyOf"), "list"))
    shape.update(properties="map", patternProperties="map")
    if dialect != D20:
        shape.update(additionalItems="single", items="tuple")
    if dialect == D7:
        shape.update(definitions="map", dependencies="mixed")
    else:
        shape.update(
            {
                "$defs": "map",
                "dependentSchemas": "map",
                "unevaluatedProperties": "single",
                "unevaluatedItems": "single",
                "contentSchema": "single",
            }
        )
    if dialect == D20:
        shape["prefixItems"] = "list"
    return shape


def children(key, value, shape, schema):
    """Yield pointer suffix, label, raw child, local required status."""
    prefix = "/" + escape(key)
    if shape == "tuple":
        shape = "list" if isinstance(value, list) else "single"
    if shape == "single":
        yield prefix, key, value, None
    elif shape == "list" and isinstance(value, list):
        for i, child in enumerate(value):
            name = f"[{i}]" if key in ("items", "prefixItems") else f"{key} · {i + 1}"
            yield f"{prefix}/{i}", name, child, None
    elif shape in ("mixed", "map") and isinstance(value, dict):
        names = schema.get("required")
        required = (
            {name for name in names if isinstance(name, str)}
            if isinstance(names, list)
            else set()
        )
        for name, child in value.items():
            if shape == "mixed" and isinstance(child, list):
                continue
            status = (name in required) if key == "properties" else None
            yield f"{prefix}/{escape(name)}", name, child, status
    else:
        raise ValueError("unexpected keyword shape")


def add_note(node, key, location, value, meaning, status="Explained"):
    node.notes.append(Note(key, location, meaning, value, status))


def valid_types(value):
    names = value if isinstance(value, list) else [value]
    allowed = {"object", "array", "number", "integer", "string", "boolean", "null"}
    return (
        bool(names)
        and all(isinstance(t, str) and t in allowed for t in names)
        and len(set(names)) == len(names)
    )


def explain(node, metadata, warn):
    schema = node.value
    known = node.dialect in LABELS
    if isinstance(schema, bool):
        node.kind = (
            ("Always passes" if schema else "Always fails") if known else "Display only"
        )
        return
    ignored = node.dialect == D7 and "$ref" in schema
    shapes = positions(node.dialect)
    if not known:
        node.kind = "Display only"
    elif ignored:
        node.kind = "Reference · Draft 7 ignores siblings"
    else:
        for key in ("title", "description"):
            if isinstance(schema.get(key), str):
                setattr(node, key, schema[key])
        types = schema.get("type")
        if "type" in schema and not valid_types(types):
            node.kind = "Invalid type"
        elif isinstance(types, str):
            node.kind = types
        elif isinstance(types, list) and all(isinstance(t, str) for t in types):
            node.kind = " | ".join(types)
        else:
            kinds = ["oneOf", "anyOf", "allOf", "$ref", "not", "if"]
            if node.dialect == D20:
                kinds.append("$dynamicRef")
            node.kind = next((k for k in kinds if k in schema), "No type restriction")
    for key, value in schema.items():
        location = node.pointer + "/" + escape(key)
        note = partial(add_note, node, key, location, value)

        if not known or (ignored and key != "$ref"):
            if ignored:
                note("Ignored beside $ref in Draft 7.", "Display only")
            elif key in metadata:
                note(metadata[key], "Custom prose only")
            else:
                note("Unknown dialect.", "Display only")
        elif key in ("title", "description") and isinstance(value, str) and value:
            continue
        elif key == "$ref" or (node.dialect == D20 and key == "$dynamicRef"):
            if isinstance(value, str):
                node.refs.append(Reference(key, value))
            else:
                warn(f"{location} must be a string")
                note("Invalid reference.", "Display only")
        elif key in shapes:
            try:
                entries = list(children(key, value, shapes[key], schema))
                if not all(
                    isinstance(child, (dict, bool)) for _, _, child, _ in entries
                ):
                    raise ValueError
            except ValueError:
                warn(f"{location} has an invalid schema position")
                note(
                    "Expected a schema or schema collection for this dialect.",
                    "Display only",
                )
                continue
            if not entries or (key == "dependencies" and len(entries) < len(value)):
                note(group_meaning(node, key))
            for entry in entries:
                yield key, entry
        elif key == "type" and not valid_types(value):
            warn(f"{location} is not a valid JSON Schema type declaration")
            note("Invalid type declaration.", "Display only")
        elif key in COMMON:
            note(COMMON[key])
        elif node.dialect != D7 and key in MODERN:
            note(MODERN[key])
        elif key == "$dynamicAnchor" and node.dialect == D20:
            note("Named target that can participate in dynamic scope.")
        elif key in ("$recursiveAnchor", "$recursiveRef") and node.dialect == D19:
            note("2019-09 recursive scope is not evaluated.", "Display only")
            warn(f"{location} is display only")
        elif key in ("format", "contentEncoding", "contentMediaType", "$vocabulary"):
            note("Shown without evaluation.", "Display only")
        else:
            note(
                metadata.get(key, "No semantics assumed."),
                "Custom prose only" if key in metadata else "Display only",
            )
