"""Optional offline interaction check against the generated large fixture."""

import argparse
from pathlib import Path
from time import perf_counter

from playwright.sync_api import sync_playwright


def check(browser, fallback, html):
    page = browser.new_page(viewport={"width": 1440, "height": 900}, offline=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)[:240]))
    page.on(
        "console",
        lambda msg: errors.append(msg.text[:240]) if msg.type == "error" else None,
    )
    page.on(
        "request",
        lambda req: (
            errors.append(req.url[:160])
            if req.url.startswith(("https:", "http:"))
            else None
        ),
    )
    page.set_default_timeout(60000)
    start = perf_counter()
    page.goto(html.resolve().as_uri())
    loc = page.locator
    loc(".card").first.wait_for()
    renderer = loc("#gpu").get_attribute("data-renderer")
    assert renderer == ("canvas" if fallback else "webgl2")
    print(f"{renderer} first cards in {perf_counter() - start:.2f}s")
    assert 1 < loc(".card").count() < 30
    assert loc("#resource option").count() == 424
    assert "17,076 dynamic sites" in loc("#graphView .status").inner_text()
    page.get_by_label("Show source", exact=True).click()
    assert 10 < loc("#source .line").count() < 100
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    before = loc("#sourcePane").bounding_box()["width"]
    loc("#splitter").press("ArrowRight")
    assert loc("#sourcePane").bounding_box()["width"] > before
    loc("#splitter").dblclick()
    page.get_by_label("Hide source").click()
    assert not loc("#sourcePane").count()
    page.get_by_label("Show source").click()
    loc("#source").wait_for()
    loc("#fit").click()
    with page.expect_download() as item:
        loc("#export").click()
    assert item.value.suggested_filename == "jvh-graph.png"
    png = item.value.path().read_bytes()
    assert png.startswith(b"\x89PNG") and len(png) > 10000
    fps = page.evaluate("""async () => {
        const board = document.querySelector('#board')
        const frame = () => new Promise(requestAnimationFrame)
        const start = await frame()
        for(let i=0;i<60;i++){
            board.dispatchEvent(new KeyboardEvent('keydown', {key:i%2?'ArrowRight':'ArrowLeft'}))
            await frame()
        }
        return 60000/(performance.now()-start)
    }""")
    print(f"60 pan frames at {fps:.1f} fps")
    loc('[aria-label="Collapse base"]').click()
    loc('[aria-label="Expand base"]').click()
    prev = loc("#zoom").inner_text()
    loc("#minus").click()
    page.wait_for_function(
        "old=>document.getElementById('zoom').textContent!==old", arg=prev
    )
    loc("#plus").click()
    loc("#map").click()
    loc("#fit").click()
    loc("#theme").click()
    assert loc("html.dark").count()
    loc("#theme").click()
    loc(".primary").filter(has_text="pipeline").click()
    assert "pipeline" in loc("#inspect .crumb").inner_text()
    loc("#query").fill("stage-orders-intake.owner")
    page.keyboard.press("Enter")
    assert "L2056–2059" in loc("#inspect .location").inner_text()
    page.get_by_role("button", name="Select line 2061", exact=True).click()
    loc("#panel").click()
    assert loc("#inspect h2").inner_text() == "version"
    page.get_by_role("button", name="Select line 2057", exact=True).click()
    loc("#panel").click()
    assert loc("#inspect h2").inner_text() == "owner"
    loc("#source .selected").first.wait_for()
    assert "../core#actor" in loc("#source").inner_text()
    loc("#inspect button").filter(has_text="Explore 6 contexts").click()
    assert loc("#context option").count() == 6
    targets = set()
    for i in range(6):
        loc("#context").select_option(str(i))
        targets.add(loc("#inspect h3 + button").inner_text())
    assert len(targets) == 4, targets
    loc("#inspect summary").filter(has_text="Active bindings").click()
    loc("#inspect details[open] button").filter(has_text="actor →").first.wait_for()
    loc("#inspect h3 + button").click()
    assert "locked#/$defs/actor" in loc("#inspect .crumb").inner_text()
    loc("#query").fill("stage-orders-intake.next")
    page.keyboard.press("Enter")
    loc(".card small").filter(has_text="Cycle").first.wait_for()
    print(
        "Verified cycle, reference navigation, source lines and six paths to four targets"
    )
    if not fallback:
        start = perf_counter()
        loc("#docs").click()
        loc("#loading").wait_for(state="hidden")
        print(f"Documentation opened in {perf_counter() - start:.2f}s")
        frame = page.frames[1]
        frame.locator("article").first.wait_for()
        frame.locator("#search").fill("stage-orders-intake.owner")
        frame.locator("#search").press("Enter")
        frame.locator("#tree a[aria-current=location]").wait_for()
        assert frame.locator("#matches").inner_text() == "1 match"
        print(f"Documentation loaded and searched in {perf_counter() - start:.2f}s")
        loc("#graph").click()
        loc(".card").first.wait_for()
    loc("#home").click()
    page.set_viewport_size({"width": 390, "height": 800})
    loc("#query").fill("stage-orders-intake.owner")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.keyboard.press("Enter")
    loc("#inspect .location").click()
    assert not loc("#inspect").count()
    assert loc("#source .selected").count() == 4
    if loc("#inspect").is_visible():
        loc("#panel").click()
    loc("#fit").click()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors[:3]
    page.close()


def check_trace(browser, html, expected):
    page = browser.new_page(offline=True, viewport={"width": 1366, "height": 820})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)[:240]))
    page.on(
        "console",
        lambda msg: errors.append(msg.text[:240]) if msg.type == "error" else None,
    )
    page.set_default_timeout(12000)
    loc = page.locator
    page.goto(html.resolve().as_uri())
    loc(".visit").first.wait_for()
    assert loc("#trace").get_attribute("aria-pressed") == "true"
    assert loc(".traceHeading div").inner_text().strip() == (
        "Valid" if expected else "Invalid"
    )
    search = page.get_by_label("Search trace")
    search.fill("/locked/owner")
    assert loc(".visit").count() == 1
    assert "locked#/$defs/actor" in loc(".visitDetails").inner_text()
    page.get_by_text("Compare scopes").click()
    loc(".card").first.wait_for()
    assert "locked#/$defs/actor" in loc("#inspect h3 + button").inner_text()
    loc("#trace").click()
    filters = page.get_by_label("Filter visits")
    if expected:
        search.fill("if → then")
        filters.select_option(label="Decisions")
        assert "if → then" in loc(".visitDetails").inner_text()
        assert loc(".visitDetails h2").inner_text() == "/audit"
        search.fill("if → else")
        assert "if → else" in loc(".visitDetails").inner_text()
        assert loc(".visitDetails h2").inner_text() == "/base"
    else:
        loc(".failedChild button").click()
        assert loc(".visitDetails h2").inner_text() == "/locked/owner/verified"
        assert "Failed · const" in loc(".visitDetails").inner_text()
        assert "true" in loc(".constraint").inner_text()
    search.fill("")
    filters.select_option(label="All visits")
    page.get_by_role("button", name="Next", exact=True).click()
    assert loc(".visit").first.get_attribute("id") == "visit-60"
    page.set_viewport_size({"width": 375, "height": 780})
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.get_by_text("View in graph").click()
    loc("#inspect").wait_for()
    assert not errors, errors[:3]
    print("Verified trace", html.name)
    page.close()


def check_expanded(browser, html):
    page = browser.new_page(viewport={"width": 1440, "height": 860}, offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)[:240]))
    page.set_default_timeout(90000)
    page.goto(html.resolve().as_uri())
    loc = page.locator
    loc(".visit").first.wait_for()
    assert loc(".traceHeading div").inner_text().strip() == "Valid"
    page.get_by_label("Search trace").fill("/locked/owner")
    assert "locked#/$defs/actor" in loc(".visitDetails").inner_text()
    loc("#graph").click()
    loc(".card").first.wait_for()
    term = "stage-domain-63-complete.owner"
    loc("#query").fill(term)
    page.keyboard.press("Enter")
    loc("#source .selected").first.wait_for()
    assert "L1026393" in loc("#inspect .location").inner_text()
    ranges = page.get_by_label("Source line range")
    assert ranges.input_value() == "1000000"
    ranges.select_option("500000")
    page.get_by_label("Select line 500001", exact=True).wait_for()
    page.get_by_label("Reveal selected lines").click()
    loc("#source .selected").first.wait_for()
    loc("#docs").click()
    loc("#loading").wait_for(state="hidden")
    frame = page.frames[1]
    frame.locator("article").first.wait_for()
    frame.locator("#search").fill(term)
    frame.locator("#search").press("Enter")
    card = frame.locator("#chapter details.card[open]").first
    card.wait_for()
    assert "../core#actor" in card.inner_text()
    card.locator(".raw").click()
    frame.locator(".resource[open] pre").filter(
        has_text="domain-63-complete"
    ).first.wait_for()
    assert not errors, errors[:3]
    page.close()
    print(
        "Verified million-line trace, source ranges, documentation search and raw schema"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    parser.add_argument("--chromium")
    parser.add_argument(
        "--expanded",
        action="store_true",
        help="check the scale.html report from stress/check_scale.py",
    )
    parser.add_argument("--traces", nargs=2, type=Path, metavar=("VALID", "INVALID"))
    args = parser.parse_args()
    with sync_playwright() as p:
        for fallback in (False, True):
            browser = p.chromium.launch(
                executable_path=args.chromium,
                args=["--disable-webgl" if fallback else "--enable-unsafe-swiftshader"],
            )
            if args.expanded:
                check_expanded(browser, args.html)
                browser.close()
                break
            check(browser, fallback, args.html)
            if args.traces:
                check_trace(browser, args.traces[0], True)
                check_trace(browser, args.traces[1], False)
            browser.close()
