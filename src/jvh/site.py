"""Deterministic local publishing; never fetch a schema over the network."""

import glob
import hashlib
import html
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path, PurePosixPath

from . import Options, build_document
from .publishing import Publishing, markdown_document
from .render import render_html

MANIFEST = ".jvh-site.json"


class IncompleteDocumentation(ValueError):
    pass


def read_manifest(path):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict) or not isinstance(value.get("files"), list):
        raise ValueError("invalid JVH site manifest")  # noqa: TRY004 - invalid saved document
    for name in value["files"]:
        if (
            not isinstance(name, str)
            or not name
            or "\\" in name
            or PurePosixPath(name).is_absolute()
            or any(part in {".", ".."} for part in name.split("/"))
            or name == MANIFEST
        ):
            raise ValueError("invalid JVH site manifest path")
    if len(set(value["files"])) != len(value["files"]):
        raise ValueError("duplicate JVH site manifest path")
    if not isinstance(value.get("versions", []), list):
        raise ValueError("invalid version manifest")  # noqa: TRY004 - invalid saved document
    return value


def collect_inputs(patterns, output=None):
    found = set()
    destination = Path(output).resolve() if output else None
    for pattern in patterns:
        path = Path(pattern)
        if path.is_dir():
            matches = (
                p
                for p in path.rglob("*")
                if p.suffix.lower() in {".json", ".yaml", ".yml"}
            )
        elif path.is_file():
            matches = [path]
        else:
            matches = [Path(p) for p in glob.glob(str(pattern), recursive=True)]
        selected = []
        for item in matches:
            item = item.resolve()
            if item.is_file() and (
                destination is None or not item.is_relative_to(destination)
            ):
                selected.append(item)
        if not selected:
            raise ValueError(f"no schema files matched: {pattern}")
        found.update(selected)
    return sorted(found)


def page_name(path, base, extension="html"):
    relative = path.relative_to(base).as_posix()
    slug = (
        "".join(c if c.isalnum() or c in "-_" else "-" for c in path.stem)[:60]
        or "schema"
    )
    return f"{slug}-{hashlib.sha256(relative.encode()).hexdigest()[:10]}.{extension}"


def commit_site(output, files, sources, metadata=None):
    """Stage all output first. Preserve unrelated files; replace owned files only."""
    if Path(output).is_symlink():
        raise ValueError("site output cannot be a symlink")
    output = Path(output).resolve()
    if any(source.resolve().is_relative_to(output) for source in sources):
        raise ValueError("site output cannot contain an input")
    if output.is_symlink() or (output.exists() and not output.is_dir()):
        raise ValueError("site output must be a directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".jvh-stage-", dir=output.parent))
    backup = None
    try:
        if output.exists():
            if not (output / MANIFEST).is_file():
                raise ValueError(
                    "existing output directory has no JVH manifest; choose a new directory"
                )
            if any(p.is_symlink() for p in output.rglob("*")):
                raise ValueError("site output cannot contain symlinks")
            shutil.copytree(output, stage, dirs_exist_ok=True)
            old = read_manifest(output / MANIFEST)
            for name in old.get("files", []):
                target = stage / name
                if not target.resolve().is_relative_to(stage) or target == stage:
                    raise ValueError("invalid site manifest path")
                target.unlink(missing_ok=True)
        for name, content in sorted(files.items()):
            target = stage / name
            if not target.resolve().is_relative_to(stage):
                raise ValueError("invalid generated path")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
        from .links import check_links

        check_links(stage)
        (stage / MANIFEST).write_text(
            json.dumps({"files": sorted(files), **(metadata or {})}, indent=2) + "\n",
            encoding="utf-8",
        )
        if output.exists():
            backup = Path(tempfile.mkdtemp(prefix=".jvh-backup-", dir=output.parent))
            backup.rmdir()
            output.rename(backup)
        try:
            stage.rename(output)
        except OSError:
            if backup:
                backup.rename(output)
            raise
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        if backup and output.exists():
            shutil.rmtree(backup, ignore_errors=True)
    return output / "index.html"


def index_html(publishing, entries, search):
    from jinja2 import Environment, PackageLoader, StrictUndefined

    environment = Environment(
        loader=PackageLoader("jvh", "assets"),
        autoescape=True,
        undefined=StrictUndefined,
    )
    payload = (
        json.dumps(search, ensure_ascii=False)
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
        .replace("&", r"\u0026")
    )
    return environment.get_template("site.html").render(
        publishing=publishing, entries=entries, search=payload
    )


def build_site(
    patterns,
    output,
    *,
    options=None,
    format="html",
    publishing=None,
    per_resource=False,
    strict=False,
    report=None,
):
    from dataclasses import replace

    if not publishing or not publishing.version:
        manifest = Path(output) / MANIFEST
        if manifest.is_file() and read_manifest(manifest).get("versions"):
            raise ValueError("use --version to update a versioned site")
    sources = collect_inputs(patterns, output)
    options = options or Options()
    publishing = publishing or Publishing()
    registrations = list(options.register) + [(p.as_uri(), p) for p in sources[1:]]
    document = build_document(
        sources[0], options=replace(options, register=registrations)
    )
    base = Path(
        os.path.commonpath([str(root.source.parent) for root in document.roots])
    )
    if report:
        for warning in document.diagnostics:
            report(warning)
    if strict and document.diagnostics:
        raise IncompleteDocumentation("strict mode stopped on schema diagnostics")
    if options.graph or options.instance:
        raise ValueError("site publishing expects documentation, not an instance trace")
    files, entries, search, pages, targets = {}, [], [], [], {}
    owners = document.resources if per_resource else document.roots
    for owner in owners:
        if per_resource:
            stem = page_name(owner.source, base).removesuffix(".html")
            suffix = hashlib.sha256(owner.uri.encode()).hexdigest()[:10]
            name = f"{stem}-{suffix}.{'md' if format == 'markdown' else 'html'}"
            nodes = [n for n in document.nodes if n.uri == owner.uri]
            resources = [owner]
        else:
            name = page_name(
                owner.source, base, "md" if format == "markdown" else "html"
            )
            nodes = [n for n in document.nodes if n.source == owner.source]
            resources = [n for n in document.resources if n.source == owner.source]
        pages.append((name, owner, nodes, resources))
        for node in nodes:
            targets[node.id] = name
        for resource in resources:
            targets[resource.raw_id] = name
    for name, owner, nodes, resources in pages:
        doc = replace(
            document, roots=[owner], nodes=nodes, resources=resources, source_text={}
        )
        profile = replace(
            publishing,
            targets=targets,
            home="index.html",
            page=name,
            validation_document=document,
        )
        files[name] = (
            markdown_document(doc, profile)
            if format == "markdown"
            else render_html(doc, profile)
        )
        entries.append(
            {"url": name, "title": owner.title or owner.name, "dialect": owner.dialect}
        )
        for node in nodes:
            search.append(
                {
                    "url": name + "#" + node.id,
                    "title": node.title or node.name,
                    "text": f"{node.path} {node.description} {node.kind} {node.uri}",
                }
            )
    files["index.html"] = index_html(publishing, entries, search)
    metadata = None
    if publishing.version:
        files, metadata = versioned_files(output, files, publishing, search)
    return commit_site(
        output, files, document.sources + publishing.dependencies, metadata
    )


def run(args, options, publishing):
    return build_site(
        args.schema,
        args.output,
        options=options,
        format=args.format,
        publishing=publishing,
        per_resource=args.per_resource,
        strict=args.strict,
        report=lambda warning: print(f"warning: {warning}", file=sys.stderr),
    )


def versioned_files(output, files, publishing, search):
    """Keep prior versions and update their navigation in the same staged build."""
    import posixpath
    import re

    output = Path(output).resolve()
    version = publishing.version
    slug = "v-" + version
    versions, retained = [], {}
    if (output / MANIFEST).is_file():
        if any(p.is_symlink() for p in output.rglob("*")):
            raise ValueError("site output cannot contain symlinks")
        previous = read_manifest(output / MANIFEST)
        versions = previous.get("versions", [])
        for item in versions:
            if not isinstance(item, dict) or not re.fullmatch(
                r"v-[A-Za-z0-9][A-Za-z0-9._-]{0,79}", item.get("slug", "")
            ):
                raise ValueError("invalid version manifest")
        for name in previous.get("files", []):
            if name == "index.html" or name.startswith(slug + "/"):
                continue
            path = output / name
            if not path.resolve().is_relative_to(output):
                raise ValueError("invalid version manifest path")
            retained[name] = path.read_text(encoding="utf-8")
    versions = [v for v in versions if v["slug"] != slug]
    versions.append({"label": version, "slug": slug, "search": search})
    versions.sort(key=lambda item: item["label"])
    retained.update({slug + "/" + name: content for name, content in files.items()})
    entries = [
        {"url": v["slug"] + "/index.html", "title": v["label"], "dialect": ""}
        for v in versions
    ]
    combined = [
        {**row, "url": v["slug"] + "/" + row["url"]}
        for v in versions
        for row in v.get("search", [])
    ]
    retained["index.html"] = index_html(publishing, entries, combined)
    for name, content in list(retained.items()):
        if not name.endswith(".html"):
            continue
        parent = posixpath.dirname(name) or "."
        current = next((v for v in versions if name.startswith(v["slug"] + "/")), None)
        heading = "Schema versions" + (": " + current["label"] if current else "")
        links = []
        for item in versions:
            url = posixpath.relpath(item["slug"] + "/index.html", parent)
            active = ' aria-current="page"' if item == current else ""
            links.append(
                f'<a href="{html.escape(url, quote=True)}"{active}>{html.escape(item["label"])}</a>'
            )
        navigation = (
            '<nav aria-label="Schema versions"><strong>'
            + html.escape(heading)
            + "</strong> · "
            + " · ".join(links)
            + "</nav>"
        )
        retained[name] = re.sub(
            r"<!--jvh-versions-->.*?<!--/jvh-versions-->",
            lambda _, navigation=navigation: (
                "<!--jvh-versions-->" + navigation + "<!--/jvh-versions-->"
            ),
            content,
            flags=re.DOTALL,
        )
    return retained, {"versions": versions}
