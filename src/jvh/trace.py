"""Instance-directed Draft 2020-12 evaluation against JVH's local index."""

from decimal import Decimal

import regex
from jsonschema import Draft202012Validator, FormatChecker, SchemaError, validators

from .discovery import DiscoveryLimit, Scopes
from .explain import D20, escape, positions
from .model import ExecutionTrace, TraceStep
from .traversal import drive

MAX_VISITS = 250_000
MAX_POINTER_CHARS = 32 * 2**20
MAX_ACTIVE = 160

# Only delegate leaf assertions. All descent goes through visit(), including
# unsuccessful alternatives, so a trace never relies on guessing from errors.
ASSERTIONS = frozenset(
    [
        "type",
        "enum",
        "const",
        "multipleOf",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "minLength",
        "maxLength",
        "pattern",
        "minItems",
        "maxItems",
        "uniqueItems",
        "minProperties",
        "maxProperties",
        "required",
        "dependentRequired",
    ]
)


SCHEMA_FORMATS = FormatChecker()


@SCHEMA_FORMATS.checks("regex", raises=regex.error)
def valid_pattern(pattern):
    if isinstance(pattern, str):
        regex.compile(pattern)
    return True


def for_meta_schema(value):
    # jsonschema's built-in metaschema checker accepts int and integral
    # float values. JVH parses JSON fractions as exact Decimals instead.
    if isinstance(value, Decimal) and value == value.to_integral_value():
        if value.adjusted() > 4300:
            raise ValueError("schema integer is too large for tracing")
        return int(value)
    if isinstance(value, dict):
        return {key: for_meta_schema(v) for key, v in value.items()}
    if isinstance(value, list):
        return [for_meta_schema(v) for v in value]
    return value


def check_deep_schema(root):
    """Check every subschema, limiting metaschema descent to one level.

    Keep collection sizes, property names and malformed values visible to
    the metaschema. Only replace valid schema containers queued for checking.
    Include the two legacy keywords still constrained by the 2020-12 meta.
    """
    shapes = positions(D20) | {"definitions": "map", "dependencies": "map"}
    pending = [root]
    checked = set()

    def enqueue(value):
        if isinstance(value, dict):
            pending.append(value)
            return True
        return value

    while pending:
        schema = pending.pop()
        if isinstance(schema, bool):
            continue
        shallow = {}
        for key, value in schema.items():
            shape = shapes.get(key)
            if shape == "single":
                value = enqueue(value)
            elif shape == "list" and isinstance(value, list):
                value = [enqueue(v) for v in value]
            elif shape == "map" and isinstance(value, dict):
                value = {k: enqueue(v) for k, v in value.items()}
            elif isinstance(value, Decimal) and value == value.to_integral_value():
                # The only integer constraints in the metaschema are bounds
                # against zero. Avoid materializing 1e100000000 as a Python int.
                value = (value > 0) - (value < 0)
            shallow[key] = value
        # Repeated stage templates often differ only in their children.
        # Queue those children first, then reuse identical local checks.
        signature = equality_key(shallow)
        if signature not in checked:
            Draft202012Validator.check_schema(shallow, format_checker=SCHEMA_FORMATS)
            if len(signature) < 128 and len(checked) < 4096:
                checked.add(signature)


def multiple_of(value, divisor, unlimited=False):
    # Compare base-ten coefficients without rounding or expanding an enormous
    # power of ten. Modular exponentiation handles very large exponent gaps.
    def parts(n):
        _, digits, exponent = Decimal(n).as_tuple()
        if not unlimited and len(digits) > 4300:
            raise ValueError("multipleOf coefficient is too large for tracing")
        return int(Decimal((0, digits, 0))), exponent, len(digits)

    if value == 0:
        return True
    a, e, length = parts(value)
    b, f, _ = parts(divisor)
    if e >= f:
        return (a * pow(10, e - f, b)) % b == 0
    return f - e < length and a % (b * 10 ** (f - e)) == 0


def integer(checker, value):
    if isinstance(value, Decimal):
        return value.is_finite() and value == value.to_integral_value()
    return Draft202012Validator.TYPE_CHECKER.is_type(value, "integer")


Validator = validators.extend(
    Draft202012Validator,
    type_checker=Draft202012Validator.TYPE_CHECKER.redefine("integer", integer),
)
LEAF = Validator({})


def execute(index, instance, name, entries):
    doc = index.doc
    if any(n.dialect != D20 for n in doc.nodes):
        from .compat_trace import execute as compatible_execute

        try:
            return compatible_execute(index, instance, name, entries)
        except SchemaError as exc:
            raise ValueError(f"invalid schema: {exc.message}") from exc
    if doc.diagnostics:
        raise ValueError(
            "cannot trace an incomplete schema graph: " + doc.diagnostics[0]
        )
    entry = index.resource(entries[0]) if entries else doc.roots[0]
    trace = ExecutionTrace(name)
    try:
        for root in doc.roots:
            if doc.unlimited:
                check_deep_schema(root.value)
            else:
                Draft202012Validator.check_schema(
                    for_meta_schema(root.value), format_checker=SCHEMA_FORMATS
                )
        drive(Evaluator(index, trace).visit(entry, instance, "", None, "entry", 0))
    except SchemaError as exc:
        raise ValueError(f"invalid Draft 2020-12 schema: {exc.message}") from exc
    except (
        DiscoveryLimit,
        RecursionError,
        ArithmeticError,
        regex.error,
        TimeoutError,
    ) as exc:
        raise ValueError(f"instance trace could not complete: {exc}") from exc
    return trace


def equality_key(value):
    """Flat, hashable JSON equality key. Object order is immaterial and
    bools must remain distinct from numbers, even inside arrays.
    """
    pending = [value]
    parts = []
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            parts.append((dict, len(item)))
            for key in sorted(item):
                pending.extend((item[key], key))
        elif isinstance(item, list):
            parts.append((list, len(item)))
            pending.extend(item)
        elif isinstance(item, bool):
            parts.append((bool, item))
        else:
            parts.append(item)
    return tuple(parts)


def container_check(key, rule, value):
    # Avoid recursive equality and repr(instance) in validation error messages.
    if key == "type":
        types = rule if isinstance(rule, list) else [rule]
        return any(LEAF.is_type(value, t) for t in types)
    if key == "const":
        return equality_key(value) == equality_key(rule)
    if key == "enum":
        actual = equality_key(value)
        return any(actual == equality_key(v) for v in rule)
    if key == "uniqueItems" and rule and isinstance(value, list):
        return len({equality_key(v) for v in value}) == len(value)
    if isinstance(value, list) and key in ("minItems", "maxItems"):
        return len(value) >= rule if key == "minItems" else len(value) <= rule
    if isinstance(value, dict) and key in ("minProperties", "maxProperties"):
        return len(value) >= rule if key == "minProperties" else len(value) <= rule
    return None


class Evaluator:
    def __init__(self, index, trace):
        self.unlimited = index.doc.unlimited
        self.trace = trace
        self.scope = Scopes(index, trace)
        self.active = set()
        self.chars = 0

    def visit(self, node, value, path, parent, via, scope):
        """Return evaluated property names or array indices, or None on failure."""
        scope = self.scope.enter(scope, node.uri)
        state = node, path, scope
        if state in self.active:
            raise ValueError(
                f"non-progressing reference cycle at {node.uri}#{node.relative} for instance #{path}"
            )
        self.chars += len(path)
        if not self.unlimited and (
            len(self.active) >= MAX_ACTIVE
            or len(self.trace.steps) >= MAX_VISITS
            or self.chars > MAX_POINTER_CHARS
        ):
            raise ValueError(
                "instance trace limit exceeded (active depth, visits or pointer budget)"
            )
        self.active.add(state)
        step = TraceStep(node, path, parent, via, scope)
        number = len(self.trace.steps)
        self.trace.steps.append(step)
        covered = set()
        step.failure = yield from self.evaluate(step, number, value, covered)
        self.active.remove(state)
        return covered if step.valid else None

    def evaluate(self, step, number, value, covered):
        node = step.node
        schema = node.value
        if isinstance(schema, bool):
            return "" if schema else "false schema"

        def descend(child, key, instance=value, path=step.pointer):
            return self.visit(child, instance, path, number, key, step.scope)

        def member(child, key, token):
            return descend(child, key, value[token], step.pointer + "/" + escape(token))

        for key, rule in schema.items():
            if key not in ASSERTIONS:
                continue
            step.checks.append(key)
            if key == "pattern":
                if isinstance(value, str) and not regex.search(rule, value, timeout=1):
                    return key
                continue
            if key == "multipleOf":
                if LEAF.is_type(value, "number") and not multiple_of(
                    value, rule, self.unlimited
                ):
                    return key
                continue
            if self.unlimited:
                passed = container_check(key, rule, value)
                if passed is False:
                    return key
                if passed is True:
                    continue
            assertion = Validator.VALIDATORS[key]
            if next(assertion(LEAF, rule, value, schema), None) is not None:
                if key == "required":
                    missing = next(k for k in rule if k not in value)
                    return f"required · missing {missing!r}"
                return key

        groups = node.groups
        if isinstance(value, dict):
            # additionalProperties uses only local siblings. unevaluatedProperties
            # also consumes annotations from successful in-place applicators.
            local = set()
            for child in groups.get("properties", ()):
                if child.name in value:
                    if (yield member(child, "properties", child.name)) is None:
                        return "properties"
                    local.add(child.name)
            for child in groups.get("patternProperties", ()):
                for name in value:
                    if regex.search(child.name, name, timeout=1):
                        if (yield member(child, "patternProperties", name)) is None:
                            return "patternProperties"
                        local.add(name)
            if "propertyNames" in groups:
                for name in value:
                    if (
                        yield descend(
                            groups["propertyNames"][0],
                            "propertyNames",
                            name,
                            step.pointer + "/" + escape(name),
                        )
                    ) is None:
                        return "propertyNames"
            if "additionalProperties" in groups:
                for name in value:
                    if name not in local:
                        if (
                            yield member(
                                groups["additionalProperties"][0],
                                "additionalProperties",
                                name,
                            )
                        ) is None:
                            return "additionalProperties"
                        local.add(name)
            covered.update(local)

        for ref in node.refs:
            target = ref.initial
            if ref.dynamic:
                target = self.trace.scopes[step.scope].get(ref.dynamic, target)
            if target is None:
                raise ValueError(f"unresolved reference {ref.literal}")
            result = yield descend(target, ref.key)
            if result is None:
                return ref.key
            covered.update(result)

        for key in ("allOf", "anyOf", "oneOf"):
            if key not in groups:
                continue
            matches = 0
            for child in groups[key]:
                result = yield descend(child, key)
                if result is not None:
                    matches += 1
                    covered.update(result)
            total = len(groups[key])
            step.decisions.append(f"{key} · {matches} of {total} matched")
            if (
                not matches
                or (key == "oneOf" and matches != 1)
                or (key == "allOf" and matches != total)
            ):
                return key

        if "not" in groups and (yield descend(groups["not"][0], "not")) is not None:
            return "not"
        if "if" in groups:
            result = yield descend(groups["if"][0], "if")
            branch = "then" if result is not None else "else"
            if result is not None:
                covered.update(result)
            step.decisions.append(
                "if → " + (branch if branch in groups else "no " + branch + " schema")
            )
            if branch in groups:
                result = yield descend(groups[branch][0], branch)
                if result is None:
                    return branch
                covered.update(result)

        if isinstance(value, dict):
            for child in groups.get("dependentSchemas", ()):
                if child.name in value:
                    result = yield descend(child, "dependentSchemas")
                    if result is None:
                        return "dependentSchemas"
                    covered.update(result)
            if "unevaluatedProperties" in groups:
                for name in value:
                    if name not in covered:
                        if (
                            yield member(
                                groups["unevaluatedProperties"][0],
                                "unevaluatedProperties",
                                name,
                            )
                        ) is None:
                            return "unevaluatedProperties"
                        covered.add(name)

        if isinstance(value, list):
            prefix = groups.get("prefixItems", ())
            for i in range(len(value)):
                if i < len(prefix):
                    child, key = prefix[i], "prefixItems"
                elif "items" in groups:
                    child, key = groups["items"][0], "items"
                else:
                    break
                if (yield member(child, key, i)) is None:
                    return key
                covered.add(i)
            if "contains" in groups:
                hits = set()
                for i in range(len(value)):
                    if (yield member(groups["contains"][0], "contains", i)) is not None:
                        hits.add(i)
                step.decisions.append(f"contains · {len(hits)} matches")
                if (
                    not schema.get("minContains", 1)
                    <= len(hits)
                    <= schema.get("maxContains", len(value))
                ):
                    return "contains"
                covered.update(hits)
            if "unevaluatedItems" in groups:
                for i in range(len(value)):
                    if i not in covered:
                        if (
                            yield member(
                                groups["unevaluatedItems"][0], "unevaluatedItems", i
                            )
                        ) is None:
                            return "unevaluatedItems"
                        covered.add(i)
        return ""
