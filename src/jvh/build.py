from pathlib import Path
from urllib.parse import urlsplit

from .explain import (
    COMMON,
    D7,
    D19,
    D20,
    D4,
    LEGACY,
    OLD_REF,
    DIALECTS,
    GROUPS,
    LABELS,
    MODERN,
    explain,
)
from .inputs import MAX_NODES, MAX_RESOURCES, Inputs
from .model import Document, Node, Options
from .registry import Index, absolute, split
from .traversal import drive


def identity(value, base, dialect, warn):
    key = "id" if dialect in (*LEGACY, D4) else "$id"
    if (
        dialect not in LABELS
        or key not in value
        or (dialect in (*OLD_REF, D7) and "$ref" in value)
    ):
        return base, "", False
    if not isinstance(value[key], str):
        warn("invalid $id (expected a string)")
        return base, "", False
    try:
        uri, anchor = split(absolute(base, value[key]))
        if anchor and (dialect not in (*OLD_REF, D7) or anchor.startswith("/")):
            raise ValueError("unsupported nonempty fragment")
        return uri, anchor, not anchor or uri != base
    except ValueError as exc:
        warn(f"invalid $id ({exc})")
        return base, "", False


def dialect_uri(value):
    if not isinstance(value, str):
        return "(invalid dialect)"
    uri = value.removesuffix("#")
    return (
        "http://" + uri.removeprefix("https://")
        if uri.startswith("https://json-schema.org/draft-")
        else uri
    )


class Builder:
    def __init__(self, options):
        self.doc = Document(unlimited=options.unlimited)
        self.inputs = Inputs(self.doc)
        self.index = Index(self.doc)
        self.index.expand = self.reference_target
        self.options = options
        self.fallback = DIALECTS.get(options.dialect, options.dialect or D20)
        self.metadata = self.inputs.read(options.keywords) if options.keywords else {}
        if not isinstance(self.metadata, dict) or not all(
            isinstance(t, str) for t in self.metadata.values()
        ):
            raise ValueError("--keywords expects an object mapping names to strings")
        self.location_chars = 0
        self.render_chars = 0

    def visit(
        self,
        source,
        retrieval,
        value,
        name,
        path,
        pointer,
        relative,
        base,
        inherited,
        required=None,
    ):
        def warn(message):
            self.doc.diagnostics.append(f"{source.name}#{pointer}: {message}")

        obj = value if isinstance(value, dict) else {}
        root = not pointer
        declared = obj.get("$schema")
        dialect = inherited
        if "$schema" in obj:
            if root or "$id" in obj or "id" in obj:
                dialect = dialect_uri(declared)
            else:
                warn(
                    "nested $schema without a resource identifier, inheriting parent dialect"
                )
        uri, anchor, resource = identity(obj, base, dialect, warn)
        if root or resource:
            relative = ""
            if dialect not in LABELS:
                warn(f"Unknown dialect {dialect}. Display only.")
        elif dialect not in LABELS:
            warn(f"Unknown nested dialect {dialect}. Display only.")
        if not self.doc.unlimited and (
            len(obj) > 16384 or len(obj) * len(pointer) > 32 * 2**20
        ):
            raise ValueError("too many keywords or oversized keyword locations")
        node = Node(
            source,
            retrieval,
            uri,
            pointer,
            relative,
            declared,
            dialect,
            name,
            path,
            value,
            required,
        )
        if not relative:
            if not self.doc.unlimited and len(self.doc.resources) >= MAX_RESOURCES:
                raise ValueError(f"resource count exceeds {MAX_RESOURCES}")
            self.doc.resources.append(node)
        self.location_chars += (
            len(pointer) + len(path) + len(uri) + len(pointer) * len(obj)
        )
        if not self.doc.unlimited and (
            len(self.doc.nodes) >= MAX_NODES or self.location_chars > 32 * 2**20
        ):
            raise ValueError(
                f"schema exceeds {MAX_NODES} nodes or 32 Mi characters of locations"
            )
        self.doc.nodes.append(node)
        if not relative and uri in self.index.resources:
            node.disambiguator = f"{source}#{pointer}"
        elif relative:
            owner = self.index.nodes[source, pointer.removesuffix(relative)]
            node.disambiguator = owner.disambiguator
        self.index.add(node, root, anchor)
        if root and obj and "$schema" not in obj and not self.options.dialect:
            recognized = (
                set(COMMON)
                | set(GROUPS)
                | set(MODERN)
                | {"type", "title", "description", "items", "contains", "format"}
            )
            if not any(k in recognized or k.startswith(("$", "x-")) for k in obj):
                warn(
                    "This may be instance data. Supply a schema or use --dialect 2020-12 to confirm a schema with custom keywords."
                )
        if (dialect in (D19, D20) or root and dialect not in LABELS) and isinstance(
            obj.get("$vocabulary"), dict
        ):
            for vocab, required_vocab in obj["$vocabulary"].items():
                supported = {"core", "applicator", "validation", "meta-data", "content"}
                if dialect == D20:
                    supported.update({"unevaluated", "format-annotation"})
                if required_vocab is True and vocab not in {
                    dialect.removesuffix("schema") + "vocab/" + k for k in supported
                }:
                    warn(f"Unsupported required vocabulary {vocab} in {uri}")
        for key, (suffix, label, child, status) in explain(node, self.metadata, warn):
            field = f"{path}.{label}" if key == "properties" else f"{path} / {key}"
            if key != "properties" and label != key:
                field += f" / {label}"
            subnode = yield self.visit(
                source,
                retrieval,
                child,
                label,
                field,
                pointer + suffix,
                relative + suffix,
                uri,
                dialect,
                status,
            )
            node.groups.setdefault(key, []).append(subnode)
        # One prose entry may be reused by many nodes.
        self.render_chars += sum(len(note.meaning) for note in node.notes)
        if not self.doc.unlimited and self.render_chars > 32 * 2**20:
            raise ValueError("explanations exceed 32 Mi characters")
        return node

    def reference_target(self, root, fragment):
        """An explicit reference may turn an otherwise unknown location into a schema."""
        value = root.value
        for token in fragment[1:].split("/"):
            token = token.replace("~1", "/").replace("~0", "~")
            try:
                value = value[int(token)] if isinstance(value, list) else value[token]
            except (KeyError, IndexError, TypeError, ValueError):
                raise ValueError("reference pointer does not exist") from None
        if not isinstance(value, (dict, bool)):
            raise ValueError("reference pointer does not identify a schema")
        pointer = root.pointer + fragment
        owner = root
        for candidate in self.doc.nodes:
            if (
                candidate.source == root.source
                and pointer.startswith(candidate.pointer + "/")
                and len(candidate.pointer) > len(owner.pointer)
            ):
                owner = candidate
        suffix = pointer[len(owner.pointer) :]
        if suffix.split("/")[1] in ("examples", "default", "enum", "const"):
            raise ValueError("pointer identifies annotation data rather than a schema")
        target = drive(
            self.visit(
                root.source,
                root.retrieval,
                value,
                pointer.rsplit("/", 1)[-1],
                "$ / referenced " + fragment,
                pointer,
                owner.relative + pointer[len(owner.pointer) :],
                owner.uri,
                owner.dialect,
            )
        )
        owner.groups.setdefault("$referenced", []).append(target)
        return target

    def build(self, schema_path):
        if not self.doc.unlimited and len(self.options.register) >= MAX_RESOURCES:
            raise ValueError(f"at most {MAX_RESOURCES - 1} registrations")
        tracing = self.options.instance is not None
        if tracing and len(self.options.entries) > 1:
            raise ValueError("instance tracing requires a single entry")
        explorer = self.options.graph or tracing
        main = Path(schema_path).resolve()
        seen = {}
        for uri, filename in [(main.as_uri(), main), *self.options.register]:
            path = Path(filename).resolve()
            if not urlsplit(uri).scheme or "#" in uri:
                raise ValueError(
                    f"expected absolute retrieval URI without a fragment: {uri}"
                )
            absolute("", uri)
            if path in seen:
                self.index.bind(self.index.resources, uri, seen[path])
                continue
            value = self.inputs.read(path, retain=explorer)
            if not isinstance(value, (dict, bool)):
                raise ValueError(  # noqa: TRY004 - invalid file contents, not a caller type error
                    f"{path}: expected a JSON Schema object or boolean, not instance data"
                )
            root = drive(
                self.visit(
                    path,
                    uri,
                    value,
                    path.name,
                    "$",
                    "",
                    "",
                    uri,
                    dialect_uri(self.fallback),
                )
            )
            self.doc.roots.append(root)
            seen[path] = root
        self.index.link()
        if (
            self.options.auto_contexts
            or self.options.entries
            or (explorer and (tracing or self.doc.roots[0].dialect in (D19, D20)))
        ):
            from .discovery import discover

            discover(self.index, self.options.entries)
        if tracing:
            from .trace import execute

            filename = Path(self.options.instance)
            self.doc.trace = execute(
                self.index,
                self.inputs.read(filename),
                filename.name,
                self.options.entries,
            )
        if self.options.contexts:
            from .contexts import demonstrate

            demonstrate(self.index, self.inputs.read(self.options.contexts))
        return self.doc


def build_document(
    schema_path: str | Path, *, options: Options | None = None
) -> Document:
    """Build an offline graph with locations, explanations and diagnostics."""
    return Builder(options or Options()).build(schema_path)
