"""JSON containers of arbitrary depth, with exact numbers and unique keys."""

import re
from decimal import Decimal
from json.decoder import scanstring

import simplejson

from .traversal import drive

SPACE = re.compile(r"[ \t\r\n]*")
NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")


def loads(text):
    pos = 0

    def peek():
        nonlocal pos
        pos = SPACE.match(text, pos).end()
        return text[pos : pos + 1]

    def expect(token):
        nonlocal pos
        if peek() != token:
            raise ValueError(f"expected {token!r} at character {pos}")
        pos += 1

    def string():
        nonlocal pos
        expect('"')
        value, pos = scanstring(text, pos)
        value.encode("utf-8")  # reject unpaired surrogates
        return value

    def read():
        nonlocal pos
        token = peek()
        if token == "{":
            pos += 1
            obj = {}
            if peek() != "}":
                while True:
                    key = string()
                    if key in obj:
                        raise ValueError(f"duplicate key {key!r}")
                    expect(":")
                    obj[key] = yield read()
                    if peek() == "}":
                        break
                    expect(",")
            pos += 1
            return obj
        if token == "[":
            pos += 1
            items = []
            if peek() != "]":
                while True:
                    items.append((yield read()))
                    if peek() == "]":
                        break
                    expect(",")
            pos += 1
            return items
        if token == '"':
            return string()
        for literal, value in (("true", True), ("false", False), ("null", None)):
            if text.startswith(literal, pos):
                pos += len(literal)
                return value
        if match := NUMBER.match(text, pos):
            pos = match.end()
            raw = match[0]
            # Keep large integers exact without changing Python's process limits.
            if len(raw) > 640 or any(c in raw for c in ".eE"):
                return Decimal(raw)
            return int(raw)
        raise ValueError(f"expected JSON value at character {pos}")

    value = drive(read())
    if peek():
        raise ValueError(f"extra data at character {pos}")
    return value


def encode(value):
    """Yield compact JSON, keeping only the active container iterators."""
    stack = []
    while True:
        if isinstance(value, dict):
            yield "{"
            stack.append((iter(value.items()), "}", True))
        elif isinstance(value, list):
            yield "["
            stack.append((enumerate(value), "]", True))
        else:
            yield simplejson.dumps(value, ensure_ascii=False, allow_nan=False)
        while stack:
            children, end, first = stack[-1]
            item = next(children, None)
            if item is None:
                yield end
                stack.pop()
                continue
            key, value = item
            if first:
                stack[-1] = children, end, False
            else:
                yield ","
            if end == "}":
                yield simplejson.dumps(key, ensure_ascii=False)
                yield ":"
            break
        else:
            return


def dumps(value):
    return "".join(encode(value))
