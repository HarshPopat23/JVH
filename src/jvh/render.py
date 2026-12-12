import simplejson
from jinja2 import Environment, PackageLoader, StrictUndefined

from .explain import LABELS, group_meaning
from .model import Document


def by_target(ref):
    groups = {}
    for choice in ref.selections:
        groups.setdefault(choice.selected, []).append(choice.route)
    return groups


def render_html(document: Document) -> str:
    env = Environment(
        loader=PackageLoader("jvh", "assets"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["pretty"] = lambda v: simplejson.dumps(v, indent=2, ensure_ascii=False)
    page = env.get_template("page.html").render(
        doc=document,
        root=document.roots[0],
        labels=LABELS,
        meaning=group_meaning,
        by_target=by_target,
    )
    if document.source_text:
        from .explorer import render_explorer

        return render_explorer(env, document, page)
    return page
