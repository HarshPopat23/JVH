"""Optional real-browser publishing check: pip install playwright, then run this."""

import argparse
import base64
import json
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

from jvh.cli import main
from jvh.preview import Watcher, preview_server
from jvh.site import build_site


def check(browser_path):
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        source = root / "invoice.json"
        source.write_text(
            json.dumps(
                {
                    "$schema": "https://json-schema.org/draft/2020-12/schema",
                    "$id": "https://example.test/invoice",
                    "title": "Invoice",
                    "description": '## Amounts\n\n| Field | Unit |\n| --- | --- |\n| total | USD |\n\n```json\n{"total": 42}\n```\n<script>window.pwned=true</script>',
                    "type": "object",
                    "properties": {"total": {"type": "number", "minimum": 0}},
                    "examples": [{"total": 42}, {"total": -1}],
                }
            ),
            encoding="utf-8",
        )
        (root / "logo.png").write_bytes(
            base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
            )
        )
        config = root / "publishing.json"
        config.write_text(
            json.dumps({"title": "Acme API", "logo": "logo.png", "accent": "#225544"})
        )
        standalone = root / "reference.html"
        assert (
            main(
                [
                    "doc",
                    str(source),
                    "--layout",
                    "reference",
                    "--check-examples",
                    "--config",
                    str(config),
                    "-o",
                    str(standalone),
                ]
            )
            == 0
        )
        site = root / "site"
        assert main(["doc", str(source), "--version", "1.0", "-o", str(site)]) == 0
        assert main(["doc", str(source), "--version", "2.0", "-o", str(site)]) == 0
        with sync_playwright() as playwright:
            browser = (
                playwright.chromium.launch(
                    executable_path=browser_path, headless=True, args=["--no-sandbox"]
                )
                if browser_path
                else playwright.chromium.launch(headless=True)
            )
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(standalone.as_uri())
            assert page.title() == "Acme API · JVH"
            assert page.locator(".description table").count() == 1
            assert page.locator(".reference-table").count() == 1
            assert page.locator(".example-passing").count() == 1
            assert page.locator(".example-failing").count() == 1
            assert page.evaluate("window.pwned") is None
            assert page.locator(".brand-logo").evaluate(
                "(image) => image.complete && image.naturalWidth > 0"
            )
            page.locator("#search").fill("total")
            # The root description and the total field both match.
            assert page.locator("#matches").inner_text() == "2 matches"
            page.emulate_media(media="print")
            assert (
                page.locator("aside").evaluate(
                    "(node) => getComputedStyle(node).display"
                )
                == "none"
            )
            pdf = page.pdf()
            assert pdf.startswith(b"%PDF-") and len(pdf) > 1000
            page.emulate_media(media="screen")
            page.goto((site / "index.html").as_uri())
            page.locator("#site-query").fill("total")
            # Both matching nodes are indexed in each of the two versions.
            assert page.locator("#site-results a").count() == 4
            page.locator("#site-results a").first.click()
            assert page.locator('nav[aria-label="Schema versions"]').count() == 1
            assert page.locator('nav[aria-label="Schema versions"] a').count() == 2
            # Preview injects reload only when served, with a real browser fetch.
            live = root / "preview"

            def build():
                build_site([source], live)

            build()
            watcher = Watcher([source], live, build)
            server = preview_server(live, watcher, port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                with page.expect_response("**/__jvh_revision"):
                    pass
                changed = json.loads(source.read_text())
                changed["title"] = "Updated invoice"
                source.write_text(json.dumps(changed))
                assert watcher.tick()
                page.wait_for_function(
                    "document.querySelector('h2 + ul').textContent.includes('Updated invoice')"
                )
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)
            assert not errors, errors
            browser.close()
    print(
        "PUBLISHING_BROWSER_OK: rendering, safe Markdown, branding, search, version links, PDF and live reload"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--browser",
        help="system Chromium executable; omit for Playwright-managed Chromium",
    )
    check(parser.parse_args().browser)
