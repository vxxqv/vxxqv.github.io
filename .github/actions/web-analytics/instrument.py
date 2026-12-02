"""Install the portfolio's hostname-scoped beacon in a built Pages site."""
from __future__ import annotations

import os
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import sys
from urllib.parse import quote

JS = Path(__file__).resolve().parents[3] / "assets" / "web-analytics.js"
BEACON = "https://static.cloudflareinsights.com/beacon.min.js"
COLLECTOR = "https://cloudflareinsights.com/cdn-cgi/rum"
MARKER = "data-portfolio-analytics"


def allow(policy: str, directive: str, *sources: str) -> str:
    """Keep the site's existing CSP, extending only the applicable directive."""
    rules = [part.strip().split() for part in policy.split(";") if part.strip()]
    by_name = {rule[0].lower(): rule for rule in reversed(rules)}
    rule = by_name.get(directive)
    if rule is None:
        if "default-src" not in by_name:
            return policy
        rule = [directive, *by_name["default-src"][1:]]
        rules.append(rule)
    for source in sources:
        if source not in rule:
            if "'none'" in rule:
                rule.remove("'none'")
            rule.append(source)
    return "; ".join(" ".join(parts) for parts in rules)


class Document(HTMLParser):
    def __init__(self, html: str, loader_url: str):
        super().__init__(convert_charrefs=False)
        self.loader_url = loader_url
        self.lines = [0, *(m.end() for m in re.finditer("\n", html))]
        self.edits = []
        self.body_end = None
        self.installed = False
        self.feed(html)
        self.close()

    def position(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_endtag(self, tag):
        if tag == "body":
            self.body_end = self.position()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "script" and (MARKER in fields or fields.get("src") == BEACON):
            self.installed = True
        if tag != "meta" or (fields.get("http-equiv") or "").lower() != "content-security-policy":
            return
        policy = fields["content"]
        revised = allow(policy, "script-src", self.loader_url, BEACON)
        if re.search(r"(?:^|;)\s*script-src-elem\s", policy, re.I):
            revised = allow(revised, "script-src-elem", self.loader_url, BEACON)
        revised = allow(revised, "connect-src", COLLECTOR)
        if revised != policy:
            meta = '<meta http-equiv="Content-Security-Policy" content="' + escape(revised, quote=True) + '">'
            start = self.position()
            self.edits.append((start, start + len(self.get_starttag_text()), meta))


def instrument(root: Path) -> None:
    root = root.resolve(strict=True)
    pages = sorted(p for p in root.rglob("*.html") if p.is_file() and not p.is_symlink())
    if not pages:
        raise ValueError(f"No HTML pages in {root}")
    loader = root / JS.name
    if loader.exists() and loader.read_bytes() != JS.read_bytes():
        raise ValueError(f"Existing asset conflicts with {loader}")
    shutil.copyfile(JS, loader)
    changed = 0
    slug = os.environ.get("GITHUB_REPOSITORY", "").split("/")[-1]
    prefix = "" if slug in ("", "vxxqv.github.io") else quote(slug) + "/"
    loader_url = f"https://vxxqv.github.io/{prefix}{JS.name}"
    for page in pages:
        html = page.read_bytes().decode("utf-8")
        doc = Document(html, loader_url)
        if doc.installed:
            continue
        url = quote(Path(os.path.relpath(loader, page.parent)).as_posix(), safe="/.")
        script = f'<script defer {MARKER} src="{url}"></script>\n'
        at = doc.body_end if doc.body_end is not None else len(html)
        doc.edits.append((at, at, script))
        for start, end, replacement in sorted(doc.edits, reverse=True):
            html = html[:start] + replacement + html[end:]
        page.write_bytes(html.encode("utf-8"))
        changed += 1
    print(f"Installed analytics on {changed} of {len(pages)} HTML pages.")


if __name__ == "__main__":
    instrument(Path(sys.argv[1]))

