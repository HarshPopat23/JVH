"""Read explicitly supplied local inputs only."""

from pathlib import Path

import simplejson

from . import deepjson

MAX_BYTES = 8 * 2**20
MAX_DEPTH = 64
MAX_RESOURCES = 1024
MAX_NODES = 65536


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def check_depth(value, depth=0):
    if depth > MAX_DEPTH:
        raise ValueError(f"JSON depth exceeds {MAX_DEPTH}")
    if isinstance(value, dict):
        for key, item in value.items():
            key.encode("utf-8")
            check_depth(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            check_depth(item, depth + 1)
    elif isinstance(value, str):
        value.encode("utf-8")


class Inputs:
    def __init__(self, document):
        self.document = document
        self.total = 0

    def read(self, filename, *, retain=False):
        path = Path(filename).resolve(strict=True)
        if not path.is_file():
            raise ValueError(f"expected a regular file: {path}")
        self.document.sources.append(path)
        with path.open("rb") as stream:
            data = stream.read(-1 if self.document.unlimited else MAX_BYTES + 1)
        self.total += len(data)
        if not self.document.unlimited and (
            len(data) > MAX_BYTES or self.total > 4 * MAX_BYTES
        ):
            raise ValueError(
                f"{path}: size limit exceeded (8 MiB per file, 32 MiB total)"
            )
        try:
            text = data.decode("utf-8-sig")
            yaml_input = path.suffix.lower() in {".yaml", ".yml"}
            if yaml_input:
                from .yamlio import loads

                value = loads(text)
                check_depth(value)
                if retain:
                    self.document.source_text[path] = simplejson.dumps(
                        value, indent=2, use_decimal=True
                    )
                return value
            if retain:
                self.document.source_text[path] = text
            if self.document.unlimited:
                return deepjson.loads(text)
            value = simplejson.loads(
                text,
                object_pairs_hook=unique_object,
                use_decimal=True,
                allow_nan=False,
            )
            check_depth(value)
        except RecursionError:
            raise ValueError(f"{path}: JSON depth exceeds {MAX_DEPTH}") from None
        except (ValueError, ArithmeticError) as exc:
            raise ValueError(
                f"{path}: invalid {'YAML' if path.suffix.lower() in {'.yaml', '.yml'} else 'JSON'}: {exc}"
            ) from None
        return value
