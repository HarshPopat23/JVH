import json
from pathlib import Path

import pytest

from jvh import build_document
from jvh.publishing import rich_description
from jvh.render import render_html


def schema(tmp_path, value=None, name="schema.json"):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            value
            if value is not None
            else {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "title": "Invoice",
                "type": "object",
                "properties": {"total": {"type": "number", "minimum": 0}},
                "required": ["total"],
            }
        ),
        encoding="utf-8",
    )
    return path


def test_descriptions_markdown_and_safety(tmp_path):
    description = '# Heading\n\n[Safe](https://example.com)\n\n| A | B |\n|---|---|\n| one | two |\n\n```json\n{"x": 1}\n```\n\n<script>alert(1)</script>\n\n[bad](javascript:alert(1))'
    page = render_html(build_document(schema(tmp_path, {"description": description})))
    assert "<h1>Heading</h1>" in page
    assert "<table>" in page and '<code class="language-json">' in page
    assert 'href="https://example.com"' in page
    assert "<script>alert(1)</script>" not in page
    assert 'href="javascript:' not in page
    assert "<img" not in str(rich_description("<img src=x onerror=alert(1)>"))


def test_markdown_export_cli(tmp_path):
    from jvh.cli import main

    path = schema(
        tmp_path,
        {
            "title": "<Invoice>",
            "description": "**Amount**",
            "properties": {"x": {"type": "integer", "examples": [3]}},
        },
    )
    output = tmp_path / "schema.md"
    assert main(["doc", str(path), "--format", "markdown", "-o", str(output)]) == 0
    content = output.read_text()
    assert "# &lt;Invoice&gt;" in content
    assert "<strong>Amount</strong>" in content
    assert "```json" in content and "integer" in content and "examples" in content
    assert main(["doc", str(path), "--format", "markdown", "-o", str(path)]) == 2


def test_batch_folders_globs_atomicity_and_collisions(tmp_path):
    from jvh.cli import main

    sources = tmp_path / "schemas"
    schema(sources, name="one/item.json")
    schema(sources, {"title": "<Another>", "type": "string"}, name="two/item.json")
    out = tmp_path / "site"
    assert main(["doc", str(sources), "-o", str(out)]) == 0
    pages = sorted(out.glob("item-*.html"))
    assert len(pages) == 2
    index = (out / "index.html").read_text()
    assert all(p.name in index for p in pages) and "&lt;Another&gt;" in index
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    assert main(["doc", str(sources / "**/*.json"), "-o", str(out)]) == 0
    assert before == {p.name: p.read_bytes() for p in out.iterdir()}
    (sources / "bad.json").write_text("{")
    assert main(["doc", str(sources), "-o", str(out)]) == 2
    assert before == {p.name: p.read_bytes() for p in out.iterdir()}
    assert main(["doc", str(tmp_path / "absent*.json"), "-o", str(out)]) == 2


@pytest.mark.parametrize("layout", ["reference", "expanded", "compact"])
def test_layouts_preserve_details(tmp_path, layout):
    from jvh.publishing import Publishing

    doc = build_document(schema(tmp_path))
    page = render_html(doc, Publishing(layout=layout))
    assert f"layout-{layout}" in page
    assert "minimum" in page and "total" in page
    assert all(f'id="{n.id}"' in page for n in doc.nodes)
    if layout == "reference":
        assert '<table class="reference-table">' in page
    if layout == "expanded":
        assert f'id="{doc.nodes[1].id}" open' in page


def test_branding_configuration_and_injection(tmp_path):
    from jvh.cli import main

    path = schema(tmp_path)
    (tmp_path / "brand.css").write_text("main { max-width: 80rem; }")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"example")
    config = tmp_path / "publishing.json"
    settings = {
        "title": "<Acme>",
        "accent": "#123456",
        "footer": "Copyright Acme",
        "custom_css": "brand.css",
        "logo": "logo.png",
        "navigation": [{"label": "Home", "url": "https://example.com"}],
    }
    config.write_text(json.dumps(settings))
    out = tmp_path / "out.html"
    assert main(["doc", str(path), "--config", str(config), "-o", str(out)]) == 0
    page = out.read_text()
    assert "&lt;Acme&gt;" in page and "Copyright Acme" in page
    assert "data:image/png;base64," in page and "--accent:#123456" in page
    assert "max-width: 80rem" in page
    before = out.read_bytes()
    for bad in [
        {"accent": "</style>"},
        {"navigation": [{"label": "x", "url": "javascript:alert(1)"}]},
        {"unknown": True},
    ]:
        config.write_text(json.dumps(bad))
        assert main(["doc", str(path), "--config", str(config), "-o", str(out)]) == 2
        assert out.read_bytes() == before
    config.write_text(json.dumps({"custom_css": "brand.css"}))
    (tmp_path / "brand.css").write_text("</style><script>bad()</script>")
    assert main(["doc", str(path), "--config", str(config), "-o", str(out)]) == 2


def test_examples_passing_failing_unchecked_and_references(tmp_path):
    from jvh.publishing import Publishing, example_results

    doc = build_document(
        schema(
            tmp_path,
            {
                "$defs": {"amount": {"type": "number", "minimum": 0}},
                "$ref": "#/$defs/amount",
                "examples": [5, -1, "5"],
            },
        )
    )
    assert [r[1] for r in example_results(doc, doc.roots[0], True)] == [
        "passing",
        "failing",
        "failing",
    ]
    assert all(r[1] == "unchecked" for r in example_results(doc, doc.roots[0], False))
    page = render_html(doc, Publishing(check_examples=True))
    assert "Example: passing" in page and "Example: failing" in page
    assert "See the example labels for validation results and coverage" in page
    for content in [
        {"x-custom": True, "examples": [1]},
        {"$ref": "https://missing.test", "examples": [1]},
        {"$schema": "https://invalid.test/schema", "examples": [1]},
    ]:
        doc = build_document(schema(tmp_path, content))
        assert example_results(doc, doc.roots[0], True)[0][1] == "unchecked"


def test_yaml_input_graph_examples_and_rejections(tmp_path):
    from decimal import Decimal

    from jvh.cli import main
    from jvh.yamlio import loads

    path = tmp_path / "schema.yaml"
    path.write_text(
        "title: Invoice\ntype: object\nproperties:\n  amount:\n    type: number\nexamples:\n  - amount: 0.123456789012345678901\n"
    )
    assert loads("amount: 0.123456789012345678901")["amount"] == Decimal(
        "0.123456789012345678901"
    )
    assert loads("date: 2025-01-01")["date"] == "2025-01-01"
    out = tmp_path / "out.html"
    assert (
        main(
            [
                "doc",
                str(path),
                "--examples-format",
                "yaml",
                "--check-examples",
                "-o",
                str(out),
            ]
        )
        == 0
    )
    assert "amount: 0.123456789012345678901" in out.read_text()
    assert "Example: passing" in out.read_text()
    assert main(["doc", str(path), "--graph", "-o", str(out)]) == 0
    for invalid in [
        "type: object\ntype: string",
        "a: &a [*a]",
        "!!python/object:os.system {}",
        "1: value",
        "number: .inf",
        "value: !!set {a: null}",
    ]:
        path.write_text(invalid)
        assert main(["doc", str(path), "-o", str(out)]) == 2


@pytest.mark.parametrize("unlimited", [False, True])
def test_multipage_resources_references_and_search(tmp_path, unlimited):
    from jvh.cli import main

    source = schema(
        tmp_path,
        {
            "$id": "https://test.example/main",
            "title": "</script><script>bad()</script>",
            "$defs": {"child": {"$id": "child", "title": "Child", "type": "string"}},
            "properties": {"value": {"$ref": "child"}},
        },
    )
    out = tmp_path / "site"
    assert (
        main(
            ["doc", str(source), "--per-resource", "-o", str(out)]
            + (["--unlimited"] if unlimited else [])
        )
        == 0
    )
    pages = list(out.glob("schema-*.html"))
    assert len(pages) == 2
    assert all("<h1>" in page.read_text() for page in pages)
    root = next(
        p
        for p in pages
        if "Context dependent" not in p.read_text() and "properties" in p.read_text()
    )
    child = next(p for p in pages if p != root)
    assert f'href="{child.name}#s-' in root.read_text()
    index = (out / "index.html").read_text()
    assert "site-query" in index and "site-data" in index and child.name in index
    assert "</script><script>bad()</script>" not in index
    assert "\\u003c/script" in index


def test_multipage_batch_external_refs_resolve_offline(tmp_path):
    from jvh.cli import main

    sources = tmp_path / "schemas"
    schema(
        sources,
        {"$id": "https://test.example/a", "$ref": "https://test.example/b"},
        "a.json",
    )
    schema(sources, {"$id": "https://test.example/b", "type": "number"}, "b.json")
    out = tmp_path / "site"
    assert main(["doc", str(sources), "-o", str(out)]) == 0
    a = next(out.glob("a-*.html"))
    b = next(out.glob("b-*.html"))
    assert f'href="{b.name}#s-' in a.read_text()
    assert "unregistered resource" not in a.read_text()


def test_print_styles_and_expansion_are_packaged(tmp_path):
    page = render_html(build_document(schema(tmp_path)))
    assert "@media print" in page and "@page { margin: 16mm;" in page
    assert "white-space: pre-wrap !important" in page
    assert "beforeprint" in page and "afterprint" in page
    assert "details:not([open])" in page
    assert "break-after: avoid" in page


def test_automation_link_checks_negative_controls_and_reproducibility(tmp_path):
    from jvh.cli import main
    from jvh.links import check_links
    from jvh.site import build_site

    path = schema(tmp_path)
    out = tmp_path / "site"
    build_site([path], out)
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    build_site([path], out)
    assert before == {p.name: p.read_bytes() for p in out.iterdir()}
    assert check_links(out) == 2
    assert main(["check-links", str(out)]) == 0
    index = out / "index.html"
    index.write_text('<a href="missing.html#absent">bad</a>')
    assert main(["check-links", str(out)]) == 2
    index.write_text('<a href="#absent">bad fragment</a>')
    with pytest.raises(ValueError, match="missing fragment"):
        check_links(out)
    index.write_text('<a href="../secret">escape</a>')
    with pytest.raises(ValueError, match="leaves site"):
        check_links(out)
    workflow = Path(".github/workflows/pages.yml").read_text()
    assert "workflow_dispatch" in workflow and "jvh check-links public" in workflow
    assert "requirements-publishing.txt" in workflow


def test_watch_rebuild_refresh_error_recovery_and_cleanup(tmp_path):
    import threading
    from urllib.request import urlopen

    from jvh.preview import Watcher, preview_server
    from jvh.site import build_site

    path = schema(tmp_path)
    out = tmp_path / "site"
    build = lambda: build_site([path], out) and None
    build()
    watcher = Watcher([path], out, build)
    assert not watcher.tick()
    path.write_text("{")
    original = (out / "index.html").read_bytes()
    assert not watcher.tick() and watcher.error
    assert (out / "index.html").read_bytes() == original
    schema(tmp_path, {"title": "Updated", "type": "string"})
    assert watcher.tick() and watcher.revision == 1 and not watcher.error
    server = preview_server(out, watcher, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}"
        with urlopen(url + "/__jvh_revision", timeout=3) as response:
            assert json.load(response)["revision"] == 1
        with urlopen(url + "/", timeout=3) as response:
            page = response.read().decode()
            assert "location.reload()" in page and "connect-src 'self'" in page
        assert "location.reload()" not in (out / "index.html").read_text()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
    assert not thread.is_alive()


def test_versions_navigation_preservation_rebuild_and_invalid_label(tmp_path):
    from jvh.cli import main
    from jvh.links import check_links

    path = schema(tmp_path)
    out = tmp_path / "site"
    assert main(["doc", str(path), "--version", "1.0", "-o", str(out)]) == 0
    first = next((out / "v-1.0").glob("schema-*.html"))
    assert "Schema versions: 1.0" in first.read_text()
    schema(tmp_path, {"title": "Second version", "type": "integer"})
    assert main(["doc", str(path), "--version", "2.0", "-o", str(out)]) == 0
    assert "Invoice" in first.read_text()
    assert "../v-2.0/index.html" in first.read_text()
    assert (
        "Schema versions: 2.0"
        in next((out / "v-2.0").glob("schema-*.html")).read_text()
    )
    assert check_links(out) == 5
    before = {
        str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()
    }
    assert main(["doc", str(path), "--version", "2.0", "-o", str(out)]) == 0
    assert before == {
        str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()
    }
    assert main(["doc", str(path), "--version", "../escape", "-o", str(out)]) == 2
    assert before == {
        str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()
    }


def test_batch_strict_keeps_previous_site(tmp_path):
    from jvh.cli import main

    path = schema(tmp_path)
    out = tmp_path / "site"
    assert main(["doc", str(path), "--site", "-o", str(out)]) == 0
    previous = (out / "index.html").read_bytes()
    schema(tmp_path, {"$ref": "https://missing.example/schema"})
    assert main(["doc", str(path), "--site", "--strict", "-o", str(out)]) == 3
    assert (out / "index.html").read_bytes() == previous


def test_examples_invalid_schema_is_unchecked(tmp_path):
    from jvh.publishing import example_results

    doc = build_document(schema(tmp_path, {"type": 42, "examples": [1]}))
    assert example_results(doc, doc.roots[0], True)[0][1] == "unchecked"


def test_automation_markdown_links_and_code_are_distinguished(tmp_path):
    from jvh.links import check_links

    (tmp_path / "index.md").write_text(
        '[Broken](missing.md)\n```html\n<a href="irrelevant">\n```'
    )
    with pytest.raises(ValueError, match="missing.md"):
        check_links(tmp_path)
    (tmp_path / "index.md").write_text(
        '<a id="ok"></a>\n[Good](#ok)\n```html\n<a href="irrelevant">\n```'
    )
    assert check_links(tmp_path) == 1


def test_batch_manifest_rejection_protects_inputs_and_unrelated_files(tmp_path):
    from jvh.cli import main
    from jvh.site import MANIFEST, build_site

    path = schema(tmp_path)
    out = tmp_path / "site"
    build_site([path], out)
    sentinel = out / "CNAME"
    sentinel.write_text("example.com")
    build_site([path], out)
    assert sentinel.read_text() == "example.com"
    before = (out / "index.html").read_bytes()
    for invalid in [
        [],
        {"files": ["../schema.json"]},
        {"files": ["/etc/passwd"]},
        {"files": [None]},
    ]:
        (out / MANIFEST).write_text(json.dumps(invalid))
        assert main(["doc", str(path), "--site", "-o", str(out)]) == 2
        assert (out / "index.html").read_bytes() == before
        assert path.is_file()


def test_batch_registered_file_outside_input_folder(tmp_path):
    from jvh import Options
    from jvh.site import build_site

    source = schema(tmp_path / "schemas", {"$ref": "https://example.test/shared"})
    shared = schema(tmp_path / "shared", {"type": "integer"}, "shared.json")
    out = tmp_path / "site"
    build_site(
        [source],
        out,
        options=Options(register=[("https://example.test/shared", shared)]),
    )
    assert len(list(out.glob("*.html"))) == 3
