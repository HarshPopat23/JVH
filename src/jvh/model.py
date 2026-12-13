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
    auto_contexts: bool = False
    entries: Sequence[str] = ()
    graph: bool = False
    instance: Path | str | None = None
    unlimited: bool = False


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
    selections: list[Selection] = field(default_factory=list)


@dataclass(eq=False, slots=True)
class Route:
    """A shared path prefix. Applicator descent within one resource is implicit."""

    number: int
    scope: int
    target: Node
    previous: Route | None
    source: Node | None
    keyword: str


@dataclass(slots=True)
class Selection:
    route: Route
    selected: Node


@dataclass
class Discovery:
    scopes: dict[int, dict[str, Node | None]] = field(default_factory=dict)
    routes: list[Route] = field(default_factory=list)
    states: int = 0
    sites: int = 0
    selections: int = 0
    complete: bool = True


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


@dataclass(slots=True)
class TraceStep:
    node: Node
    pointer: str
    parent: int | None
    via: str
    scope: int
    failure: str = ""
    checks: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)

    @property
    def valid(self):
        return not self.failure


@dataclass
class ExecutionTrace:
    name: str
    mode: str = "evaluation"
    steps: list[TraceStep] = field(default_factory=list)
    scopes: dict[int, dict[str, Node | None]] = field(default_factory=dict)

    @property
    def valid(self):
        return self.steps[0].valid


@dataclass
class Document:
    sources: list[Path] = field(default_factory=list)
    roots: list[Node] = field(default_factory=list)
    resources: list[Node] = field(default_factory=list)
    nodes: list[Node] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
    discovery: Discovery | None = None
    source_text: dict[Path, str] = field(default_factory=dict)
    trace: ExecutionTrace | None = None
    unlimited: bool = False
