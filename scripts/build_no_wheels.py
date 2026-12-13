"""Publish the popular packages with no wheel for the Pythons the tracker scans (#382): one page from
data/coverage.json.

    python scripts/build_no_wheels.py data/coverage.json _site

Writes <site>/no-wheels/index.html listing, in download-rank order, every scanned package whose
latest release has no wheel on any target and builds from source on at least one, and adds the page
to <site>/sitemap.xml. A package is listed only when every cell is known (no `unknown`, no lookup
error), so a failed lookup can't put a package with a wheel on the list; `bundled` still counts as no
wheel, since that build is Pyodide's own, not one the package publishes. The scan covers current
Pythons only, so a listed release may still have wheels for older ones, and the page says so; one
with no sdist either (`missing` everywhere) can't install at all, so it isn't listed. Each row links
the package's page on this site and, when the scan recorded one, its issue tracker. Runs at publish time; nothing is committed, so a
package drops off the page the night it ships a wheel. Plain HTML, no JavaScript, under the
site's usual CSP.
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

if __package__:  # imported as scripts.build_no_wheels (the tests)
    from . import build_campaigns
else:
    import build_campaigns

BASE_URL = build_campaigns.BASE_URL
CSP = build_campaigns.CSP
UPSTREAM_DOC = "https://github.com/wheelgap/tracker/blob/main/docs/adding-wheels-upstream.md"


def listed(package: dict) -> bool:
    """Whether a scanned package goes on the page: no wheel on any target, a build from source on at least
    one, and every cell known (an `unknown` cell or a lookup error means the scan can't say). build_pages.py
    links the page from exactly these packages' pages."""
    results = package.get("results") or []
    return not package.get("error") and "wheel" not in results and "unknown" not in results and "source" in results


def no_wheel_packages(scan: dict) -> list[dict]:
    """The listed packages, in rank order."""
    return [p for p in sorted(scan["packages"], key=lambda p: p["rank"]) if listed(p)]


def oldest_python(scan: dict) -> str:
    """The oldest CPython the scan checks, e.g. "3.13": the page's claims hold from there on."""
    versions = [t["python"].rstrip("t") for t in scan.get("targets") or [] if t.get("python", "")[:1].isdigit()]
    return min(versions, key=lambda v: tuple(int(x) for x in v.split(".")), default="3.13")


def valid_issues_url(url: object) -> bool:
    """An https:// URL with a host, printable ASCII only, no spaces or control characters, and no user@ part.

    The same rule build_pages.py applies before linking a package's issue tracker.
    """
    if not isinstance(url, str) or not url.isascii() or not url.isprintable() or " " in url:
        return False
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and bool(parts.hostname) and "@" not in parts.netloc
    except ValueError:
        return False


def page(packages: list[dict], total: int, oldest: str = "3.13") -> str:
    e = html.escape
    rows = "\n".join(
        f'          <tr><td>{p["rank"]}</td>'
        f'<td><a href="../p/{e(build_campaigns.canonical(p["name"]))}/">{e(p["name"])}</a></td>'
        f'<td>{e(p["version"] or "")}</td><td>{f"{p['downloads']:,}" if isinstance(p.get("downloads"), int) else ""}</td>'
        f'<td>{f"""<a href="{e(p["issues_url"])}">issue tracker</a>""" if valid_issues_url(p.get("issues_url")) else ""}</td></tr>'
        for p in packages
    )
    body = (
        f"        {build_campaigns.table_open('Popular packages with no wheel, by download rank', 'caption-no-wheels')}\n"
        '          <thead><tr><th scope="col">Rank</th><th scope="col">Package</th><th scope="col">Latest version</th>'
        '<th scope="col">Downloads (30 days)</th><th scope="col">Ask upstream</th></tr></thead>\n'
        f"          <tbody>\n{rows}\n          </tbody>\n"
        "        </table></div>\n"
        if packages
        else '        <p class="note">Every scanned package ships a wheel.</p>\n'
    )
    summary = (
        f"{len(packages)} of the {total:,} most downloaded PyPI packages publish no wheel for Python {oldest} "
        "or newer, so every install of them there builds from source."
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="{CSP}">
  <title>Popular packages with no wheel · wheelgap tracker</title>
  <meta name="description" content="{e(summary)}">
{build_campaigns.og_tags("Popular packages with no wheel · wheelgap tracker", summary, BASE_URL + "no-wheels/")}
  <link rel="canonical" href="{e(BASE_URL)}no-wheels/">
{build_campaigns.stylesheets("../")}
  <link rel="icon" href="../favicon.svg" type="image/svg+xml">
</head>
<body>
{build_campaigns.site_header("../")}
  <header class="wrap" id="page_content">
    <h1>Popular packages with no wheel</h1>
    <p class="lede">{e(summary)} That is a build on every install — slow, and an install failure wherever the build needs a compiler that isn't there.</p>
  </header>
  <main class="wrap">
    <section>
      <h2>The list</h2>
      <p class="note">From the latest scan of the top {total:,} packages: a package is listed when its latest release has no wheel for any Python ({oldest} and newer) or platform the tracker scans, builds from source on at least one, and every result is known. Some of these still have wheels for older Pythons only. A build Pyodide bundles itself doesn't count as the package shipping a wheel, and a release with no sdist either can't install at all, so it isn't listed. The fix is usually one wheel next to the sdist — for a pure-Python project, a single <code>py3-none-any</code> wheel — and often a one-line change to the release workflow; <a href="{UPSTREAM_DOC}">how to get a missing wheel added upstream</a> covers asking. This page is rebuilt with every scan, so a package drops off it when it ships a wheel.</p>
{body}    </section>
  </main>
{build_campaigns.FOOTER}
</body>
</html>
"""


def build(coverage_path: Path, site: Path) -> int:
    scan = json.loads(coverage_path.read_text(encoding="utf-8"))
    packages = no_wheel_packages(scan)
    (site / "no-wheels").mkdir(parents=True, exist_ok=True)
    html_page = page(packages, len(scan["packages"]), oldest_python(scan))
    (site / "no-wheels" / "index.html").write_text(html_page, encoding="utf-8")
    build_campaigns.add_to_sitemap(site, [f"{BASE_URL}no-wheels/"])
    return len(packages)


if __name__ == "__main__":
    coverage, site = (Path(p) for p in sys.argv[1:3])
    print(f"no-wheels: {build(coverage, site)} packages on the page")
