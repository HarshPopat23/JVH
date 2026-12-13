"""Presentation helpers shared by standalone documentation and published sites."""

import re
from dataclasses import dataclass, field

import nh3
from markdown_it import MarkdownIt
from markupsafe import Markup

_MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table")


def rich_description(value):
    """Disable raw HTML, then sanitize generated markup and URL schemes."""
    return Markup(
        nh3.clean(
            _MARKDOWN.render(value),
            tags={
                "p",
                "br",
                "hr",
                "h1",
                "h2",
                "h3",
                "h4",
                "h5",
                "h6",
                "a",
                "strong",
                "em",
                "s",
                "blockquote",
                "ul",
                "ol",
                "li",
                "pre",
                "code",
                "table",
                "thead",
                "tbody",
                "tr",
                "th",
                "td",
            },
            attributes={"a": {"href", "title"}, "code": {"class"}},
            url_schemes={"http", "https", "mailto"},
            link_rel="noopener noreferrer",
        )
    )


def markdown_document(document, publishing=None):
    """Portable Markdown with stable anchors and the same explanation model."""
    import html

    import simplejson

    def text(value):
        return html.escape(str(value)).replace("[", r"\[").replace("]", r"\]")

    def code(value, example=False):
        language = (
            "yaml" if example and publishing.examples_format == "yaml" else "json"
        )
        if language == "yaml":
            from .yamlio import dumps

            body = dumps(value)
        else:
            body = simplejson.dumps(value, ensure_ascii=False, indent=2)
        fence = "`" * max(
            3, max((len(run) for run in re.findall(r"`+", body)), default=0) + 1
        )
        return f"{fence}{language}\n{body}\n{fence}\n"

    publishing = publishing or Publishing()
    output = [
        f"# {text(publishing.title or document.roots[0].title or document.roots[0].name)}\n"
    ]
    for node in document.nodes:
        output.extend(
            [
                f'<a id="{node.id}"></a>\n',
                f"## {text(node.path or node.name)}\n",
                f"**Type:** {text(node.kind)} · **Dialect:** {text(node.dialect)}\n",
            ]
        )
        if node.required is not None:
            output.append("**Required**\n" if node.required else "**Optional**\n")
        if node.description:
            # Sanitized HTML is valid in GitHub/MkDocs Markdown. This preserves
            # tables and fences without allowing raw schema-authored HTML.
            output.append(str(rich_description(node.description)) + "\n")
        for ref in node.refs:
            destination = (
                f"[{text(ref.literal)}]({publishing.href(ref.initial)})"
                if ref.initial
                else text(ref.error)
            )
            output.append(f"**{text(ref.key)}:** {destination}\n")
            if ref.dynamic:
                output.append(
                    "Context dependent: the initial target is not a promise of the runtime target.\n"
                )
        for note in node.notes:
            if note.key == "examples":
                output.append("### examples\n")
                for value, status, message in example_results(
                    publishing.validation_document or document,
                    node,
                    publishing.check_examples,
                ):
                    output.extend(
                        [
                            f"**Example: {status}** — {text(message)}\n",
                            code(value, True),
                        ]
                    )
            elif note.key != "description":
                output.extend(
                    [
                        f"### {text(note.key)}\n",
                        text(note.meaning) + "\n",
                        code(note.value),
                    ]
                )
    output.append("## Diagnostics\n")
    output.extend(text(item) + "\n" for item in document.diagnostics)
    if publishing.footer:
        output.extend(["---\n", text(publishing.footer)])
    return "\n".join(output)


@dataclass
class Publishing:
    layout: str = "detail"
    title: str = ""
    accent: str = "#5142cb"
    logo: str = ""
    navigation: list = field(default_factory=list)
    footer: str = ""
    css: str = ""
    check_examples: bool = False
    examples_format: str = "json"
    targets: dict = field(default_factory=dict)
    home: str = ""
    page: str = ""
    validation_document: object = None
    version: str = ""
    versions: list = field(default_factory=list)
    dependencies: list = field(default_factory=list)

    def href(self, node, raw=False):
        identifier = node.raw_id if raw else node.id
        return self.targets.get(identifier, "") + "#" + identifier


def safe_url(value):
    from urllib.parse import urlsplit

    if not isinstance(value, str) or any(ord(c) < 32 for c in value) or "\\" in value:
        raise ValueError("navigation URL must be a printable string")
    parts = urlsplit(value)
    if parts.scheme and parts.scheme not in {"https", "http", "mailto"}:
        raise ValueError("unsafe navigation URL scheme")
    if value.startswith("//"):
        raise ValueError("protocol-relative navigation URLs are not supported")
    return value


def load_publishing(args):
    import base64
    import json
    import re
    from pathlib import Path

    config = {}
    dependencies = []
    base = Path.cwd()
    if args.config:
        source = Path(args.config).resolve(strict=True)
        base = source.parent
        if source.stat().st_size > 1024 * 1024:
            raise ValueError("publishing config exceeds 1 MiB")
        from .inputs import unique_object

        config = json.loads(
            source.read_text(encoding="utf-8"), object_pairs_hook=unique_object
        )
        dependencies.append(source)
    keys = {"title", "accent", "logo", "navigation", "footer", "custom_css", "layout"}
    if not isinstance(config, dict) or set(config) - keys:
        raise ValueError("unknown publishing configuration fields")
    for key in keys - {"navigation"}:
        if key in config and not isinstance(config[key], str):
            raise ValueError(f"{key} must be a string")
    result = Publishing(
        layout=args.layout or config.get("layout", "detail"),
        title=config.get("title", ""),
        accent=config.get("accent", "#5142cb"),
        footer=config.get("footer", ""),
    )
    if result.layout not in {"detail", "reference", "expanded", "compact"}:
        raise ValueError("unknown publishing layout")
    if not re.fullmatch(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?", result.accent):
        raise ValueError("accent must be a hex color")
    nav = config.get("navigation", [])
    if not isinstance(nav, list):
        raise ValueError("navigation must be a list")  # noqa: TRY004 - invalid config contents
    for item in nav:
        if (
            not isinstance(item, dict)
            or set(item) != {"label", "url"}
            or not isinstance(item["label"], str)
        ):
            raise ValueError("navigation entries require label and url")
        result.navigation.append({"label": item["label"], "url": safe_url(item["url"])})
    if "custom_css" in config:
        path = (base / config["custom_css"]).resolve(strict=True)
        if path.stat().st_size > 1024 * 1024:
            raise ValueError("custom CSS exceeds 1 MiB")
        result.css = path.read_text(encoding="utf-8")
        if "<" in result.css:
            raise ValueError("custom CSS cannot contain HTML")
        dependencies.append(path)
    if "logo" in config:
        path = (base / config["logo"]).resolve(strict=True)
        if path.stat().st_size > 2 * 1024 * 1024:
            raise ValueError("logo exceeds 2 MiB")
        data = path.read_bytes()
        mime = next(
            (
                mime
                for signature, mime in [
                    (b"\x89PNG\r\n\x1a\n", "image/png"),
                    (b"\xff\xd8\xff", "image/jpeg"),
                    (b"GIF87a", "image/gif"),
                    (b"GIF89a", "image/gif"),
                ]
                if data.startswith(signature)
            ),
            None,
        )
        if mime is None:
            raise ValueError("logo must be a PNG, JPEG or GIF image")
        result.logo = f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
        dependencies.append(path)
    if args.version is not None:
        if not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", args.version
        ) or args.version in {".", ".."}:
            raise ValueError(
                "version must be a safe label of up to 80 letters, digits, dots, underscores or hyphens"
            )
        result.version = args.version
    result.examples_format = args.examples_format
    result.check_examples = args.check_examples
    result.dependencies = dependencies
    return result


def example_results(document, node, enabled):
    """Check node-authored examples, never claim custom assertions were checked."""
    if not isinstance(node.value, dict) or not isinstance(
        node.value.get("examples"), list
    ):
        return []
    examples = node.value["examples"]
    reason = ""
    if not enabled:
        reason = "Example checking was not requested."
    elif document.diagnostics:
        reason = "Schema graph has diagnostics; validation is incomplete."
    elif any(ref.dynamic for n in document.nodes for ref in n.refs):
        reason = "A dynamic or recursive scope needs an explicit evaluation entry."
    elif any(
        note.status != "Explained"
        and note.key
        not in {"format", "contentEncoding", "contentMediaType", "$vocabulary"}
        for n in document.nodes
        for note in n.notes
    ):
        reason = "A schema keyword has no executable semantics in this checker."
    if reason:
        return [(value, "unchecked", reason) for value in examples]
    from jsonschema import validators
    from jsonschema.exceptions import SchemaError
    from referencing import Registry

    from .compat_trace import CLASSES, SPECS
    from .explain import D6, D7, D19, D20
    from .trace import for_meta_schema, integer

    if node.dialect not in CLASSES:
        return [
            (value, "unchecked", "Unsupported schema dialect.") for value in examples
        ]
    try:
        registry = Registry()
        for resource in document.resources:
            if resource.dialect not in SPECS:
                raise ValueError("Unsupported referenced dialect")
            registry = registry.with_resource(
                resource.uri, SPECS[resource.dialect].create_resource(resource.value)
            )
            registry = (
                registry.with_resource(
                    resource.retrieval,
                    SPECS[resource.dialect].create_resource(resource.value),
                )
                if not resource.pointer
                else registry
            )
        cls = CLASSES[node.dialect]
        cls.check_schema(for_meta_schema(node.value))
        if node.dialect in {D6, D7, D19, D20}:
            cls = validators.extend(
                cls, type_checker=cls.TYPE_CHECKER.redefine("integer", integer)
            )
        validator = cls(
            node.value, registry=registry, _resolver=registry.resolver(node.uri)
        )
    except (ValueError, KeyError, TypeError, RecursionError, SchemaError) as exc:
        return [
            (value, "unchecked", f"Cannot prepare checker: {exc}") for value in examples
        ]
    results = []
    from jsonschema.exceptions import SchemaError, _WrappedReferencingError

    for value in examples:
        try:
            error = next(validator.iter_errors(value), None)
            status = "failing" if error else "passing"
            message = (
                error.message
                if error
                else "Schema assertions pass; format and content annotations are not asserted."
            )
        except (
            ValueError,
            TypeError,
            KeyError,
            RecursionError,
            SchemaError,
            _WrappedReferencingError,
        ) as exc:
            status, message = "unchecked", f"Could not complete validation: {exc}"
        results.append((value, status, message))
    return results
