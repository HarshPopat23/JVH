import argparse
import os
import sys
import webbrowser
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import Options, build_document, render_html


def registration(value):
    uri, _, path = value.partition("=")
    if not uri or not path:
        raise argparse.ArgumentTypeError("expected URI=PATH")
    return uri, Path(path)


def write_page(path, text, sources):
    output = path.resolve()
    if output.exists() and not output.is_file():
        raise ValueError(f"expected regular output file: {output}")
    if any(
        output == source.resolve() or (output.exists() and output.samefile(source))
        for source in sources
    ):
        raise ValueError(f"output aliases an input file: {output}")
    # Replace only a complete page, even if the destination already exists.
    with NamedTemporaryFile(dir=output.parent, delete=False) as temp:
        try:
            temp.write(text.encode("utf-8"))
            temp.close()
            os.replace(temp.name, output)
        finally:
            Path(temp.name).unlink(missing_ok=True)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="jvh",
        description="Offline JSON Schema documentation (default Draft 2020-12)",
    )
    doc = parser.add_subparsers(required=True).add_parser(
        "doc", help="build a searchable HTML document"
    )
    doc.add_argument("schema", type=Path)
    doc.add_argument(
        "--instance",
        type=Path,
        metavar="PATH",
        help="trace one JSON instance against a Draft 2020-12 schema (implies --graph, exit 1 if invalid)",
    )
    doc.add_argument(
        "--graph",
        "--all",
        action="store_true",
        help="add the offline graph, inspector and dynamic scope views (automatic discovery for Draft 2020-12)",
    )
    doc.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("schema-doc.html"),
        help="default: schema-doc.html",
    )
    doc.add_argument(
        "--open", action="store_true", help="open the completed local file"
    )
    doc.add_argument(
        "--dialect",
        help="fallback only: 7, 2019-09, 2020-12 (default), or a dialect URI",
    )
    doc.add_argument(
        "--register",
        type=registration,
        action="append",
        default=[],
        metavar="URI=PATH",
        help="add a local resource (repeatable)",
    )
    doc.add_argument(
        "--auto-contexts",
        action="store_true",
        help="discover reachable Draft 2020-12 dynamic scopes from the input root",
    )
    doc.add_argument(
        "--entry",
        action="append",
        default=[],
        metavar="URI",
        help="choose an entry resource instead of the input root (repeatable, implies --auto-contexts)",
    )
    doc.add_argument("--contexts", type=Path, help="reference paths in JSON")
    doc.add_argument(
        "--keywords", type=Path, help="JSON object of custom keyword descriptions"
    )
    doc.add_argument(
        "--strict", action="store_true", help="exit 3 without writing on any diagnostic"
    )
    args = parser.parse_args(argv)
    try:
        options = Options(
            args.dialect,
            args.register,
            args.contexts,
            args.keywords,
            auto_contexts=args.auto_contexts,
            entries=args.entry,
            graph=args.graph,
            instance=args.instance,
        )
        document = build_document(args.schema, options=options)
        if result := document.discovery:
            status = "complete" if result.complete else "incomplete"
            print(
                f"Discovery {status} · {result.states} states · {result.sites} sites · {result.selections} selections",
                file=sys.stderr,
            )
        if trace := document.trace:
            outcome = "valid" if trace.valid else "invalid"
            count = sum(s.via == "$dynamicRef" for s in trace.steps)
            print(
                f"Instance {outcome} · {len(trace.steps)} visits · {count} dynamic references",
                file=sys.stderr,
            )
        for warning in document.diagnostics:
            print(f"warning: {warning}", file=sys.stderr)
        if args.strict and document.diagnostics:
            return 3
        output = write_page(args.output, render_html(document), document.sources)
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"jvh: {exc}", file=sys.stderr)
        return 2
    print(output, flush=True)
    if args.open:
        try:
            if not webbrowser.open(output.as_uri()):
                raise webbrowser.Error("no available browser")
        except (webbrowser.Error, OSError, ValueError, RuntimeError) as exc:
            print(f"warning: could not open {output} ({exc})", file=sys.stderr)
    return 1 if trace and not trace.valid else 0
