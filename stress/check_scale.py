"""Reproducible opt-in stress run. No sidecars or network required."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from check_large import replay
from large import DOMAINS, generate

from jvh import Options, build_document
from jvh.cli import write_page
from jvh.render import render_chunks


def workflow(folder):
    start = perf_counter()
    path = folder / "expanded.schema.json"
    domains = DOMAINS + tuple(f"domain-{i}" for i in range(64))
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(generate(domains), stream, indent=2)
        stream.write("\n")
    with path.open(encoding="utf-8") as stream:
        lines = sum(1 for _ in stream)
    assert lines > 1_000_000 and path.stat().st_size > 8 * 2**20
    instance = Path(__file__).with_name("large.valid.json")
    doc = build_document(path, options=Options(instance=instance, unlimited=True))
    assert not doc.diagnostics and doc.discovery.complete
    assert doc.trace.valid and doc.discovery.states > 1_000_000
    assert len(doc.nodes) > 65_536 and len(doc.resources) > 1_024
    # The core is shared across domains. Each domain adds 52 stages.
    assert doc.discovery.sites == 20 + len(domains) * 52 * 41
    assert doc.discovery.selections == 6 * doc.discovery.sites
    assert any(
        step.pointer == "/locked/owner"
        and step.via == "$dynamicRef"
        and step.node.uri.endswith("/profiles/locked")
        for step in doc.trace.steps
    )
    print(
        f"{lines:,} lines · {len(doc.nodes):,} nodes · {len(doc.resources):,} resources · "
        f"{doc.discovery.states:,} states · {doc.discovery.selections:,} selections · "
        f"{len(doc.trace.steps):,} visits in {perf_counter() - start:.1f}s",
        flush=True,
    )
    replay(doc, doc.discovery.sites)
    output = write_page(folder / "scale.html", render_chunks(doc), doc.sources)
    print(
        f"PASS · {output.stat().st_size:,} HTML bytes in {perf_counter() - start:.1f}s total"
    )


def depth(folder):
    path = folder / "deep.json"
    instance = folder / "instance.json"
    depth = 2_048
    path.write_text('{"items":' * depth + '{"type":"integer"}' + "}" * depth)
    instance.write_text("[" * depth + "42" + "]" * depth)
    doc = build_document(path, options=Options(instance=instance, unlimited=True))
    assert doc.trace.valid and len(doc.trace.steps) == depth + 1
    assert doc.trace.steps[-1].pointer == "/0" * depth
    assert doc.nodes[-1].pointer == "/items" * depth
    write_page(folder / "deep.html", render_chunks(doc), doc.sources)
    print(f"PASS · {depth:,} nested schemas and instance arrays")


def breadth(folder):
    path = folder / "wide.json"
    instance = folder / "array.json"
    path.write_text('{"items":true}')
    instance.write_text("[" + "0," * 300_000 + "0]")
    doc = build_document(path, options=Options(instance=instance, unlimited=True))
    assert doc.trace.valid and len(doc.trace.steps) == 300_002
    assert doc.trace.steps[-1].pointer == "/300000"
    write_page(folder / "wide.html", render_chunks(doc), doc.sources)
    print("PASS · 300,002 visits")


def check(folder):
    depth(folder)
    breadth(folder)
    workflow(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--keep", type=Path, help="write fixtures and reports to a new directory"
    )
    args = parser.parse_args()
    if args.keep:
        if args.keep.exists():
            parser.error("--keep needs a new directory")
        args.keep.mkdir(parents=True)
        check(args.keep)
        print((args.keep / "scale.html").resolve())
    else:
        with TemporaryDirectory() as directory:
            check(Path(directory))
