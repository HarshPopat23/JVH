import simplejson
from jinja2 import Environment, PackageLoader, StrictUndefined

from . import deepjson
from .explain import LABELS, group_meaning
from .model import Document
from .publishing import Publishing, example_results, rich_description


def by_target(ref):
    groups = {}
    for choice in ref.selections:
        groups.setdefault(choice.selected, []).append(choice.route)
    return groups


def render_html(document: Document, publishing=None) -> str:
    return "".join(render_chunks(document, publishing))


def render_chunks(document: Document, publishing=None):
    """Generate incrementally so the CLI never needs a second complete page."""
    env = Environment(
        loader=PackageLoader("jvh", "assets"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    from .yamlio import dumps as yaml_dumps

    env.filters["example"] = (
        yaml_dumps
        if publishing and publishing.examples_format == "yaml"
        else lambda value: simplejson.dumps(value, indent=2, ensure_ascii=False)
    )
    env.filters["markdown"] = rich_description
    env.filters["pretty"] = lambda v: simplejson.dumps(v, indent=2, ensure_ascii=False)
    if document.unlimited:
        env.filters["pretty"] = deepjson.dumps
    template = env.get_template("page.html")
    # The explorer can page through linked cards. Standalone documents keep
    # every card in the HTML, including when JavaScript is unavailable.
    paged = 256 if document.unlimited and document.source_text else 0
    context = {
        "examples": lambda node: example_results(
            (
                publishing.validation_document
                if publishing and publishing.validation_document
                else document
            ),
            node,
            bool(publishing and publishing.check_examples),
        ),
        "publishing": publishing or Publishing(),
        "paged": paged,
        "doc": document,
        "encode": deepjson.encode,
        "root": document.roots[0],
        "labels": LABELS,
        "meaning": group_meaning,
        "by_target": by_target,
    }
    if paged:
        from .explorer import render_explorer

        book = template.make_module(context)
        return render_explorer(
            env, document, [str(book)], chapters(book, document, paged)
        )
    page = template.stream(**context)
    page.enable_buffering(128)
    if document.source_text:
        from .explorer import render_explorer

        return render_explorer(env, document, page)
    return page


def chapters(book, document, size):
    for start in range(0, len(document.nodes), size):
        yield (
            f"cards-{start // size}",
            (book.card(n, not n.pointer) for n in document.nodes[start : start + size]),
        )
    for resource in document.resources:
        yield resource.raw_id, deepjson.encode(resource.value)
