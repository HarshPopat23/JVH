"""Validation adapters for pre-Draft-3 core keywords."""

from decimal import Decimal
from copy import deepcopy
from jsonschema import Draft3Validator, ValidationError, validators
from .explain import D0, D1, D2


def properties(validator, rules, instance, schema):
    if not isinstance(instance, dict):
        return
    for name, subschema in rules.items():
        if name not in instance:
            if subschema.get("optional", False) is not True:
                yield ValidationError(f"missing required property {name!r}")
            continue
        yield from validator.descend(
            instance[name], subschema, path=name, schema_path=name
        )
        requires = subschema.get("requires")
        if isinstance(requires, str):
            if requires not in instance:
                yield ValidationError(f"{name!r} requires {requires!r}")
        elif isinstance(requires, dict):
            yield from validator.descend(instance, requires)


def items(validator, rule, instance, schema):
    if not isinstance(instance, list):
        return
    if isinstance(rule, list):
        for i, item in enumerate(instance):
            child = rule[i] if i < len(rule) else schema.get("additionalProperties", {})
            yield from validator.descend(item, child, path=i, schema_path=i)
    else:
        for i, item in enumerate(instance):
            yield from validator.descend(item, rule, path=i)


def bound(key, equality):
    def check(validator, rule, instance, schema):
        if not validator.is_type(instance, "number"):
            return
        exclusive = schema.get(equality, True) is False
        failed = instance < rule if key == "minimum" else instance > rule
        if failed or (exclusive and instance == rule):
            yield ValidationError(f"value violates {key}")

    return check


def decimals(validator, places, instance, schema):
    if validator.is_type(instance, "number"):
        value = Decimal(str(instance))
        _, digits, exponent = value.as_tuple()
        digits = list(digits)
        while digits and digits[-1] == 0:
            digits.pop()
            exponent += 1
        if max(0, -exponent) > places:
            yield ValidationError("value exceeds maxDecimal")


LEGACY_VALIDATORS = {}
for dialect in (D0, D1, D2):
    operations = dict(Draft3Validator.VALIDATORS)
    for key in ("additionalItems", "dependencies", "patternProperties", "uniqueItems"):
        operations.pop(key, None)
    operations.update(
        properties=properties,
        items=items,
        minimum=bound("minimum", "minimumCanEqual"),
        maximum=bound("maximum", "maximumCanEqual"),
    )
    if dialect in (D0, D1):
        operations.pop("divisibleBy", None)
        operations["maxDecimal"] = decimals
    else:
        operations["uniqueItems"] = Draft3Validator.VALIDATORS["uniqueItems"]
    cls = validators.extend(Draft3Validator, validators=operations)
    cls.VALIDATORS = operations
    meta = deepcopy(Draft3Validator.META_SCHEMA)
    meta["id"] = dialect
    for key in (
        "additionalItems",
        "dependencies",
        "patternProperties",
        "required",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "divisibleBy",
        "uniqueItems",
    ):
        meta["properties"].pop(key, None)
    meta["properties"].update(
        {
            "optional": {"type": "boolean"},
            "minimumCanEqual": {"type": "boolean"},
            "maximumCanEqual": {"type": "boolean"},
            "requires": {"type": ["string", {"$ref": "#"}]},
        }
    )
    if dialect in (D0, D1):
        meta["properties"]["maxDecimal"] = {"type": "integer", "minimum": 0}
    else:
        meta["properties"]["divisibleBy"] = {
            "type": "number",
            "minimum": 0,
            "exclusiveMinimum": True,
        }
        meta["properties"]["uniqueItems"] = {"type": "boolean"}
    cls.META_SCHEMA = meta
    LEGACY_VALIDATORS[dialect] = cls
