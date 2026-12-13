"""The no-wheels page (#382): which packages are listed, and the page built from them."""

import json

from scripts import build_no_wheels
from table_checks import check_tables

W, S, M, U, B = "wheel", "source", "missing", "unknown", "bundled"


def package(rank, name, results, **changes):
    return {"rank": rank, "name": name, "version": "1.0", "downloads": 1000 * rank,
            "error": None, "results": list(results), **changes}


def scan(packages):
    return {"schema": 1, "generated": "2026-12-13T03:20:00+00:00", "packages": packages}


def test_only_packages_with_no_wheel_anywhere_are_listed():
    packages = [
        package(3, "sdist-only", [S, S, M]),
        package(1, "has-a-wheel", [W, S, M]),
        package(2, "bundled-only", [B, S, M]),  # Pyodide's own build is not a published wheel
        package(4, "not-looked-up", [U, S, M]),  # unknown: the scan can't say it ships no wheel
        package(5, "lookup-failed", [S, S, M], error="timeout"),
        package(6, "nothing-installs", [M, M, B]),  # no wheel and no sdist: it fails, it doesn't build
    ]
    listed = build_no_wheels.no_wheel_packages(scan(packages))
    assert [p["name"] for p in listed] == ["bundled-only", "sdist-only"]  # rank order


def test_the_page_lists_rank_version_downloads_and_issue_tracker(tmp_path):
    data = scan([
        package(488, "pyspark", [S, M], version="4.3.0", downloads=47911489,
                issues_url="https://github.com/apache/spark/issues"),
        package(1, "boto3", [W, W]),
        package(767, "docopt", [S, S], version="0.6.2", downloads=24693142),
    ])
    (tmp_path / "coverage.json").write_text(json.dumps(data), encoding="utf-8")
    assert build_no_wheels.build(tmp_path / "coverage.json", tmp_path) == 2
    page = (tmp_path / "no-wheels" / "index.html").read_text(encoding="utf-8")
    assert check_tables(page) == ["Popular packages with no wheel, by download rank"]
    assert "2 of the 3 most downloaded PyPI packages publish no wheel for Python 3.13 or newer" in page
    assert '<a href="../p/pyspark/">pyspark</a>' in page
    assert "<td>4.3.0</td><td>47,911,489</td>" in page
    assert '<a href="https://github.com/apache/spark/issues">issue tracker</a>' in page
    assert "boto3" not in page  # a package with a wheel isn't on it
    assert "docopt" in page
    assert "https://wheelgap.github.io/tracker/no-wheels/" in (
        tmp_path / "sitemap.xml").read_text(encoding="utf-8")


def test_a_package_with_a_bad_issue_tracker_url_gets_no_link():
    packages = [package(1, "pkg", [S], issues_url="javascript:alert(1)")]
    page = build_no_wheels.page(packages, 1)
    assert "javascript:" not in page
    assert "issue tracker" not in page


def test_the_page_names_the_oldest_python_the_scan_checks():
    data = scan([package(1, "pkg", [S])])
    data["targets"] = [{"python": "3.14t"}, {"python": "3.14"}, {"python": "3.15"}]
    assert build_no_wheels.oldest_python(data) == "3.14"
    assert "for Python 3.14 or newer" in build_no_wheels.page(build_no_wheels.no_wheel_packages(data), 1, "3.14")


def test_a_package_page_links_the_list_only_for_a_listed_package():
    from scripts import build_pages

    assert build_pages.build_no_wheels.listed(package(1, "pkg", [S, M]))
    for results in ([W, S], [U, S], [M, M], [B, M]):
        assert not build_pages.build_no_wheels.listed(package(1, "pkg", results))
