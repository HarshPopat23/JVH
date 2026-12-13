"""2019-09 evaluated-property annotations, including schema-valued additionalProperties."""

import regex
from jsonschema import ValidationError
from referencing.jsonschema import lookup_recursive_ref


def property_keys(validator, instance, schema):
    if isinstance(schema, bool):
        return set()
    keys = set(schema.get("properties", {})) & instance.keys()
    patterns = schema.get("patternProperties", {})
    matched = {
        name
        for name in instance
        if any(regex.search(pattern, name, timeout=1) for pattern in patterns)
    }
    keys.update(matched)
    if "additionalProperties" in schema:
        extra = instance.keys() - set(schema.get("properties", {})) - matched
        sub = validator.evolve(schema=schema["additionalProperties"])
        keys.update(name for name in extra if sub.is_valid(instance[name]))
    for keyword in ("$ref", "$recursiveRef"):
        if keyword in schema:
            resolved = (
                lookup_recursive_ref(validator._resolver)
                if keyword == "$recursiveRef"
                else validator._resolver.lookup(schema[keyword])
            )
            sub = validator.evolve(
                schema=resolved.contents, _resolver=resolved.resolver
            )
            keys.update(property_keys(sub, instance, resolved.contents))
    for name, subschema in schema.get("dependentSchemas", {}).items():
        if name in instance:
            keys.update(
                property_keys(validator.evolve(schema=subschema), instance, subschema)
            )
    for keyword in ("allOf", "anyOf", "oneOf"):
        for subschema in schema.get(keyword, []):
            sub = validator.evolve(schema=subschema)
            if sub.is_valid(instance):
                keys.update(property_keys(sub, instance, subschema))
    if "if" in schema:
        passed = validator.evolve(schema=schema["if"]).is_valid(instance)
        if passed:
            keys.update(
                property_keys(
                    validator.evolve(schema=schema["if"]), instance, schema["if"]
                )
            )
        branch = "then" if passed else "else"
        if branch in schema:
            sub = validator.evolve(schema=schema[branch])
            keys.update(property_keys(sub, instance, schema[branch]))
    if "unevaluatedProperties" in schema:
        sub = validator.evolve(schema=schema["unevaluatedProperties"])
        keys.update(
            name for name in instance.keys() - keys if sub.is_valid(instance[name])
        )
    return keys


def unevaluated_properties(validator, rule, instance, schema):
    if not isinstance(instance, dict):
        return
    keys = property_keys(validator, instance, schema)
    for name in instance.keys() - keys:
        errors = list(validator.descend(instance[name], rule, path=name))
        if errors:
            yield ValidationError("unevaluated property failed", context=errors)
