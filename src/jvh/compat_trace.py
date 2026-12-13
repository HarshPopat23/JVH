"""Record actual validator descent for historical and 2019-09 instances."""

from attrs import fields
from jsonschema import (
    Draft3Validator,
    Draft4Validator,
    Draft6Validator,
    Draft7Validator,
    Draft201909Validator,
    Draft202012Validator,
    validators,
)
from referencing import Registry
from referencing.jsonschema import (
    DRAFT3,
    DRAFT4,
    DRAFT6,
    DRAFT7,
    DRAFT201909,
    DRAFT202012,
)
from .explain import D3, D4, D6, D7, D19, D20, EARLY, escape
from .legacy import LEGACY_VALIDATORS
from .model import ExecutionTrace, TraceStep

CLASSES = dict(
    zip(
        (D3, D4, D6, D7, D19, D20),
        (
            Draft3Validator,
            Draft4Validator,
            Draft6Validator,
            Draft7Validator,
            Draft201909Validator,
            Draft202012Validator,
        ),
    )
)
CLASSES.update(LEGACY_VALIDATORS)
SPECS = dict(
    zip(
        (D3, D4, D6, D7, D19, D20),
        (DRAFT3, DRAFT4, DRAFT6, DRAFT7, DRAFT201909, DRAFT202012),
    )
)
SPECS.update(dict.fromkeys(EARLY, DRAFT3))


def execute(index, instance, name, entries):
    from .build import dialect_uri
    from .trace import MAX_ACTIVE, MAX_VISITS, for_meta_schema, integer

    doc = index.doc
    if doc.diagnostics:
        raise ValueError(
            "cannot trace an incomplete schema graph: " + doc.diagnostics[0]
        )
    entry = index.resource(entries[0]) if entries else doc.roots[0]
    for node in doc.resources:
        CLASSES[node.dialect].check_schema(for_meta_schema(node.value))
    registry = Registry()
    for uri, node in index.resources.items():
        if node is not None:
            registry = registry.with_resource(
                uri, SPECS[node.dialect].create_resource(node.value)
            )
    trace = ExecutionTrace(name, mode="validator-visits")
    from .discovery import Scopes

    scopes = Scopes(index, trace)
    stack = []
    by_identity = {id(n.value): n for n in doc.nodes if isinstance(n.value, dict)}
    active = set()
    classes = {}

    def enter(schema, pointer, via):
        node = by_identity.get(id(schema))
        if node is None:
            parent = trace.steps[stack[-1]].node if stack else entry
            group = parent.groups.get(via, ())
            node = next((n for n in group if n.value is schema), parent)
        key = id(schema), pointer
        if key in active:
            raise ValueError("non-progressing reference cycle in instance trace")
        if not doc.unlimited and (
            len(stack) >= MAX_ACTIVE or len(trace.steps) >= MAX_VISITS
        ):
            raise ValueError("instance trace limit exceeded")
        active.add(key)
        parent_scope = trace.steps[stack[-1]].scope if stack else 0
        scope = scopes.enter(parent_scope, node.uri)
        step = TraceStep(node, pointer, stack[-1] if stack else None, via, scope)
        number = len(trace.steps)
        trace.steps.append(step)
        stack.append(number)
        return step, key

    def wrap(key, operation):
        def validate(validator, rule, value, schema):
            step = trace.steps[stack[-1]]
            step.checks.append(key)
            for error in operation(validator, rule, value, schema) or ():
                if not step.failure:
                    step.failure = key
                yield error

        return validate

    for dialect, base in CLASSES.items():
        checker = base.TYPE_CHECKER
        if dialect in (D6, D7, D19, D20):
            checker = checker.redefine("integer", integer)
        operations = dict(base.VALIDATORS)
        if dialect in EARLY:

            def legacy_reference(validator, ref, value, schema):
                node = by_identity[id(schema)]
                target, _ = index.target(node.uri, ref)
                yield from validator.descend(
                    value, target.value, resolver=registry.resolver(target.uri)
                )

            operations["$ref"] = legacy_reference
        if dialect == D19:
            from .evaluated import unevaluated_properties

            operations["unevaluatedProperties"] = unevaluated_properties
        cls = validators.extend(
            base,
            {key: wrap(key, op) for key, op in operations.items()},
            type_checker=checker,
        )
        classes[dialect] = cls

    for dialect, cls in classes.items():
        original_descend = cls.descend

        def descend(
            self,
            instance,
            schema,
            path=None,
            schema_path=None,
            resolver=None,
            original=original_descend,
        ):
            parent = trace.steps[stack[-1]]
            pointer = parent.pointer + ("/" + escape(path) if path is not None else "")
            via = parent.checks[-1] if parent.checks else "schema"
            step, key = enter(schema, pointer, via)
            try:
                for error in original(
                    self, instance, schema, path, schema_path, resolver
                ):
                    step.failure = step.failure or str(
                        error.validator or "false schema"
                    )
                    yield error
            finally:
                stack.pop()
                active.remove(key)

        cls.descend = descend
        original_is_valid = cls.is_valid

        def is_valid(self, instance, *args, original=original_is_valid, **kwargs):
            # Validators also call is_valid internally when collecting
            # annotations and probing conditional branches. Keep those probes
            # from turning a successful enclosing evaluation into a failure.
            step = trace.steps[stack[-1]]
            failure, checks = step.failure, list(step.checks)
            start = len(trace.steps)
            try:
                return original(self, instance, *args, **kwargs)
            finally:
                step.failure, step.checks = failure, checks
                del trace.steps[start:]

        cls.is_valid = is_valid

        def evolve(self, **changes):
            schema = changes.setdefault("schema", self.schema)
            declared = (
                dialect_uri(schema.get("$schema"))
                if isinstance(schema, dict) and "$schema" in schema
                else None
            )
            target = classes.get(declared, self.__class__)
            for field in fields(self.__class__):
                if field.init and field.alias not in changes:
                    changes[field.alias] = getattr(self, field.name)
            return target(**changes)

        cls.evolve = evolve

    root, key = enter(entry.value, "", "entry")
    try:
        validator = classes[entry.dialect](
            entry.value, registry=registry, _resolver=registry.resolver(entry.uri)
        )
        for error in validator.iter_errors(instance):
            root.failure = root.failure or str(error.validator or "schema")
    except RecursionError as exc:
        raise ValueError("instance trace exceeded validator recursion depth") from exc
    finally:
        stack.pop()
        active.remove(key)
    return trace
