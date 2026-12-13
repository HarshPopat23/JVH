"""Check local links and fragments without network requests."""

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.hrefs = []
        self.duplicates = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if identifier := attrs.get("id"):
            if identifier in self.ids:
                self.duplicates.add(identifier)
            self.ids.add(identifier)
        if tag == "a" and "href" in attrs:
            self.hrefs.append(attrs["href"])


def check_links(directory):
    root = Path(directory).resolve(strict=True)
    pages = {}
    errors = []
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() in {".html", ".md"} and path.is_file():
            parser = Links()
            text = path.read_text(encoding="utf-8")
            if path.suffix.lower() == ".md":
                from markdown_it import MarkdownIt

                for token in MarkdownIt("commonmark", {"html": True}).parse(text):
                    if token.type == "html_block":
                        parser.feed(token.content)
                    for child in token.children or []:
                        if child.type == "html_inline":
                            parser.feed(child.content)
                        elif child.type == "link_open":
                            parser.hrefs.append(child.attrGet("href"))
            else:
                parser.feed(text)
            pages[path] = parser
            errors.extend(
                f"{path.relative_to(root)}: duplicate id {identifier}"
                for identifier in sorted(parser.duplicates)
            )
    if not pages:
        raise ValueError("no documentation pages to check")
    for path, page in pages.items():
        for href in page.hrefs:
            if not isinstance(href, str):
                errors.append(f"{path.name}: link has no URL")
                continue
            parts = urlsplit(href)
            if parts.scheme in {"http", "https", "mailto"} or parts.netloc:
                continue
            if parts.scheme:
                errors.append(f"{path.name}: unsupported link {href}")
                continue
            destination = (
                (
                    (root / unquote(parts.path).lstrip("/"))
                    if parts.path.startswith("/")
                    else (path.parent / unquote(parts.path))
                ).resolve()
                if parts.path
                else path
            )
            if not destination.is_relative_to(root):
                errors.append(f"{path.name}: link leaves site: {href}")
                continue
            if destination.is_dir():
                destination /= "index.html"
            if not destination.is_file():
                errors.append(f"{path.name}: missing link: {href}")
            elif parts.fragment and (
                destination not in pages
                or unquote(parts.fragment) not in pages[destination].ids
            ):
                errors.append(f"{path.name}: missing fragment: {href}")
    if errors:
        raise ValueError("broken documentation links:\n" + "\n".join(errors[:30]))
    return len(pages)
