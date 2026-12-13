import argparse
import os
import sys
import webbrowser
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import Options, build_document
from .render import render_chunks
from .site import IncompleteDocumentation


def registration(value):
    uri, _, path = value.partition("=")
    if not uri or not path:
        raise argparse.ArgumentTypeError("expected URI=PATH")
    return uri, Path(path)


def write_page(path, chunks, sources):
    output = path.resolve()
    if output.exists() and not output.is_file():
        raise ValueError(f"expected regular output file: {output}")
    if any(
        output == source.resolve() or (output.exists() and output.samefile(source))
        for source in sources
    ):
        raise ValueError(f"output aliases an input file: {output}")
    # Replace only a complete page, even if the destination already exists.
    pending = None
    try:
        with NamedTemporaryFile(dir=output.parent, delete=False) as temp:
            pending = Path(temp.name)
            for chunk in chunks:
                temp.write(chunk.encode("utf-8"))
        os.replace(pending, output)
        pending = None
    finally:
        # Windows requires a closed handle even if rendering failed mid-stream.
        if pending is not None:
            pending.unlink(missing_ok=True)
    return output


def open_browser(uri, label=None):
    try:
        if not webbrowser.open(uri):
            raise webbrowser.Error("no available browser")
    except (webbrowser.Error, OSError, ValueError, RuntimeError) as exc:
        print(f"warning: could not open {label or uri} ({exc})", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="jvh",
        description="Offline JSON Schema documentation (default Draft 2020-12)",
    )
    commands = parser.add_subparsers(required=True, dest="command")
    check = commands.add_parser(
        "check-links", help="check local documentation links and fragments"
    )
    check.add_argument("directory", type=Path)
    doc = commands.add_parser("doc", help="build searchable schema documentation")
    doc.add_argument(
        "schema", nargs="+", help="schema files, folders or quoted glob patterns"
    )
    doc.add_argument("--examples-format", choices=("json", "yaml"), default="json")
    doc.add_argument(
        "--check-examples",
        action="store_true",
        help="validate schema-authored examples where executable semantics are known",
    )
    doc.add_argument("--config", type=Path, help="publishing configuration JSON")
    doc.add_argument("--layout", choices=("reference", "expanded", "compact"))
    doc.add_argument(
        "--version",
        help="publish a named schema version with navigation to other versions (implies --site)",
    )
    doc.add_argument(
        "--watch",
        action="store_true",
        help="rebuild and refresh a loopback-only local site preview",
    )
    doc.add_argument(
        "--port", type=int, default=8000, help="local preview port (default 8000)"
    )
    doc.add_argument(
        "--per-resource",
        action="store_true",
        help="publish a separate page for each identified resource (implies --site)",
    )
    doc.add_argument(
        "--site", action="store_true", help="publish an indexed documentation directory"
    )
    doc.add_argument("--format", choices=("html", "markdown"), default="html")
    doc.add_argument(
        "--unlimited",
        action="store_true",
        help="remove JVH size, depth, discovery and trace budgets for trusted local inputs (uses available memory and disk)",
    )
    doc.add_argument(
        "--instance",
        type=Path,
        metavar="PATH",
        help="trace one JSON instance against its declared schema dialect (implies --graph, exit 1 if invalid)",
    )
    doc.add_argument(
        "--graph",
        "--all",
        action="store_true",
        help="add the offline graph, inspector and dynamic scope views (recursive/dynamic discovery for 2019-09 and 2020-12)",
    )
    doc.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="output file or site directory (defaults: schema-doc.html, schema-doc.md, schema-docs)",
    )
    doc.add_argument(
        "--open", action="store_true", help="open the completed local file"
    )
    doc.add_argument(
        "--dialect",
        help="fallback only: 0, 1, 2, 3, 4, 6, 7, 2019-09, 2020-12 (default), or a dialect URI",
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
        help="discover reachable 2019-09 recursive and 2020-12 dynamic scopes from the input root",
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
        if args.command == "check-links":
            from .links import check_links

            count = check_links(args.directory)
            print(f"LINKS_OK: {count} pages")
            return 0
        batch = (
            args.watch
            or args.site
            or args.version is not None
            or args.per_resource
            or len(args.schema) > 1
            or Path(args.schema[0]).is_dir()
            or any(c in args.schema[0] for c in "*?[")
        )
        if args.output is None:
            args.output = Path(
                "schema-docs"
                if batch
                else (
                    "schema-doc.md" if args.format == "markdown" else "schema-doc.html"
                )
            )
        if args.format == "markdown" and (args.graph or args.instance):
            raise ValueError(
                "Markdown export cannot contain an interactive graph or instance trace"
            )
        options = Options(
            args.dialect,
            args.register,
            args.contexts,
            args.keywords,
            auto_contexts=args.auto_contexts,
            entries=args.entry,
            graph=args.graph,
            instance=args.instance,
            unlimited=args.unlimited,
        )
        from .publishing import load_publishing

        publishing = load_publishing(args)
        if not 0 <= args.port <= 65535:
            raise ValueError("preview port must be between 0 and 65535")
        if args.watch:
            if args.graph or args.instance:
                raise ValueError("--watch publishes docs; omit --graph and --instance")
            from .preview import serve

            return serve(args, options)
        if batch:
            if args.graph or args.instance:
                raise ValueError(
                    "batch publishing does not accept --graph or --instance"
                )
            from .site import run

            output = run(args, options, publishing)
            print(output, flush=True)
            if args.open:
                open_browser(output.as_uri(), output)
            return 0
        document = build_document(Path(args.schema[0]), options=options)
        document.sources.extend(publishing.dependencies)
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
        if args.format == "markdown":
            from .publishing import markdown_document

            output = write_page(
                args.output, [markdown_document(document, publishing)], document.sources
            )
        else:
            output = write_page(
                args.output, render_chunks(document, publishing), document.sources
            )
    except IncompleteDocumentation as exc:
        print(f"jvh: {exc}", file=sys.stderr)
        return 3
    except MemoryError:
        print("jvh: insufficient memory to finish this document", file=sys.stderr)
        return 2
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"jvh: {exc}", file=sys.stderr)
        return 2
    print(output, flush=True)
    if args.open:
        open_browser(output.as_uri(), output)
    return 1 if trace and not trace.valid else 0
