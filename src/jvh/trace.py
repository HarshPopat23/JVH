"""Instance-directed Draft 2020-12 evaluation against JVH's local index."""

from decimal import Decimal

import regex
from jsonschema import Draft202012Validator, FormatChecker, SchemaError, validators

from .discovery import DiscoveryLimit, Scopes
from .explain import D20, escape
from .model import ExecutionTrace, TraceStep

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


def multiple_of(value, divisor):
    # Compare base-ten coefficients without rounding or expanding an enormous
    # power of ten. Modular exponentiation handles very large exponent gaps.
    def parts(n):
        _, digits, exponent = Decimal(n).as_tuple()
        if len(digits) > 4300:
            raise ValueError("multipleOf coefficient is too large for tracing")
        return int(Decimal((0, digits, 0))), exponent

    if value == 0:
        return True
    a, e = parts(value)
    b, f = parts(divisor)
    if e >= f:
        return (a * pow(10, e - f, b)) % b == 0
    return f - e <= 4300 and a % (b * 10 ** (f - e)) == 0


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
        raise ValueError("instance tracing requires Draft 2020-12 schemas")
    if doc.diagnostics:
        raise ValueError(
            "cannot trace an incomplete schema graph: " + doc.diagnostics[0]
        )
    entry = index.resource(entries[0]) if entries else doc.roots[0]
    trace = ExecutionTrace(name)
    try:
        for root in doc.roots:
            Draft202012Validator.check_schema(
                for_meta_schema(root.value), format_checker=SCHEMA_FORMATS
            )
        Evaluator(index, trace).visit(entry, instance, "", None, "entry", 0)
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


class Evaluator:
    def __init__(self, index, trace):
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
        if (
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
        step.failure = self.evaluate(step, number, value, covered)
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
                if LEAF.is_type(value, "number") and not multiple_of(value, rule):
                    return key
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
                    if member(child, "properties", child.name) is None:
                        return "properties"
                    local.add(child.name)
            for child in groups.get("patternProperties", ()):
                for name in value:
                    if regex.search(child.name, name, timeout=1):
                        if member(child, "patternProperties", name) is None:
                            return "patternProperties"
                        local.add(name)
            if "propertyNames" in groups:
                for name in value:
                    if (
                        descend(
                            groups["propertyNames"][0],
                            "propertyNames",
                            name,
                            step.pointer + "/" + escape(name),
                        )
                        is None
                    ):
                        return "propertyNames"
            if "additionalProperties" in groups:
                for name in value:
                    if name not in local:
                        if (
                            member(
                                groups["additionalProperties"][0],
                                "additionalProperties",
                                name,
                            )
                            is None
                        ):
                            return "additionalProperties"
                        local.add(name)
            covered.update(local)

        for ref in node.refs:
            target = ref.initial
            if ref.dynamic:
                target = self.trace.scopes[step.scope].get(ref.dynamic, target)
            if target is None:
                raise ValueError(f"unresolved reference {ref.literal}")
            result = descend(target, ref.key)
            if result is None:
                return ref.key
            covered.update(result)

        for key in ("allOf", "anyOf", "oneOf"):
            if key not in groups:
                continue
            matches = 0
            for child in groups[key]:
                result = descend(child, key)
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

        if "not" in groups and descend(groups["not"][0], "not") is not None:
            return "not"
        if "if" in groups:
            result = descend(groups["if"][0], "if")
            branch = "then" if result is not None else "else"
            if result is not None:
                covered.update(result)
            step.decisions.append(
                "if → " + (branch if branch in groups else "no " + branch + " schema")
            )
            if branch in groups:
                result = descend(groups[branch][0], branch)
                if result is None:
                    return branch
                covered.update(result)

        if isinstance(value, dict):
            for child in groups.get("dependentSchemas", ()):
                if child.name in value:
                    result = descend(child, "dependentSchemas")
                    if result is None:
                        return "dependentSchemas"
                    covered.update(result)
            if "unevaluatedProperties" in groups:
                for name in value:
                    if name not in covered:
                        if (
                            member(
                                groups["unevaluatedProperties"][0],
                                "unevaluatedProperties",
                                name,
                            )
                            is None
                        ):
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
                if member(child, key, i) is None:
                    return key
                covered.add(i)
            if "contains" in groups:
                hits = {
                    i
                    for i in range(len(value))
                    if member(groups["contains"][0], "contains", i) is not None
                }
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
                            member(groups["unevaluatedItems"][0], "unevaluatedItems", i)
                            is None
                        ):
                            return "unevaluatedItems"
                        covered.add(i)
        return ""
