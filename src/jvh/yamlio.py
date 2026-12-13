"""Safe, JSON-compatible YAML without aliases or executable Python tags."""

import re
from copy import deepcopy
from decimal import Decimal

import yaml


class SchemaLoader(yaml.SafeLoader):
    yaml_implicit_resolvers = deepcopy(yaml.SafeLoader.yaml_implicit_resolvers)


# Dates remain strings; use the JSON spelling of booleans, not YAML 1.1 yes/no.
for key, resolvers in SchemaLoader.yaml_implicit_resolvers.items():
    SchemaLoader.yaml_implicit_resolvers[key] = [
        (tag, pattern)
        for tag, pattern in resolvers
        if tag not in {"tag:yaml.org,2002:timestamp", "tag:yaml.org,2002:bool"}
    ]
SchemaLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool",
    re.compile(r"^(?:true|false|True|False|TRUE|FALSE)$"),
    list("tTfF"),
)
SchemaLoader.add_implicit_resolver(
    "tag:yaml.org,2002:float",
    re.compile(r"^[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)[eE][-+]?[0-9]+$"),
    list("-+0123456789."),
)


def mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str):
            raise ValueError("YAML object keys must be strings")  # noqa: TRY004 - invalid file contents
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = loader.construct_object(value_node)
    return result


def decimal(loader, node):
    value = Decimal(loader.construct_scalar(node).replace("_", ""))
    if not value.is_finite():
        raise ValueError("YAML numbers must be finite")
    return value


SchemaLoader.add_constructor("tag:yaml.org,2002:map", mapping)
SchemaLoader.add_constructor("tag:yaml.org,2002:float", decimal)


def loads(text):
    try:
        for event in yaml.parse(text):
            if isinstance(event, yaml.events.AliasEvent):
                raise ValueError(  # noqa: TRY004 - aliases are an input-policy violation
                    "YAML aliases are not supported; expand them explicitly"
                )
        value = yaml.load(text, Loader=SchemaLoader)

        def compatible(item):
            if isinstance(item, dict):
                return all(
                    isinstance(k, str) and compatible(v) for k, v in item.items()
                )
            if isinstance(item, list):
                return all(compatible(v) for v in item)
            return item is None or isinstance(item, (str, bool, int, Decimal))

        if not compatible(value):
            raise ValueError("YAML value is not JSON-compatible")
        return value
    except yaml.YAMLError as exc:
        raise ValueError(str(exc)) from None


class SchemaDumper(yaml.SafeDumper):
    pass


SchemaDumper.add_representer(
    Decimal,
    lambda dumper, value: dumper.represent_scalar(
        "tag:yaml.org,2002:float", str(value)
    ),
)


def dumps(value):
    return yaml.dump(value, Dumper=SchemaDumper, allow_unicode=True, sort_keys=False)
