from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Options:
    dialect: str | None = None
    register: Sequence[tuple[str, Path | str]] = ()
    contexts: Path | str | None = None
    keywords: Path | str | None = None


@dataclass
class Note:
    key: str
    location: str
    meaning: str
    value: Any
    status: str = "Explained"


@dataclass
class Reference:
    key: str
    literal: str
    initial: Node | None = None
    dynamic: str = ""
    error: str = ""


@dataclass
class Context:
    label: str
    entry: str
    steps: list[str]
    scope: list[str]
    selected: Node


@dataclass(eq=False)
class Node:
    source: Path
    retrieval: str
    uri: str
    pointer: str
    relative: str
    declared: str | None
    dialect: str
    name: str
    path: str
    value: dict | bool
    required: bool | None = None
    disambiguator: str = ""
    kind: str = ""
    description: str = ""
    title: str = ""
    notes: list[Note] = field(default_factory=list)
    groups: dict[str, list[Node]] = field(default_factory=dict)
    refs: list[Reference] = field(default_factory=list)
    contexts: list[Context] = field(default_factory=list)

    @property
    def id(self):
        return identifier(self.uri, self.relative, self.disambiguator)

    @property
    def raw_id(self):
        return "raw-" + identifier(self.uri, "", self.disambiguator)


def identifier(*parts):
    return "s-" + sha256("\0".join(parts).encode()).hexdigest()[:24]


@dataclass
class Document:
    sources: list[Path] = field(default_factory=list)
    roots: list[Node] = field(default_factory=list)
    resources: list[Node] = field(default_factory=list)
    nodes: list[Node] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
