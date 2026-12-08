from types import SimpleNamespace as NS

from app.services.comparison import compare_scans


def row(url, cls, kind="Link", status=None, source="https://s.test/"):
    return NS(url=url, classification=cls, resource_type=kind, http_status=status, final_url=None, error_message=None, source_page=source)


def scan(*rows, depth=1, pages=10, scanned=3):
    return NS(results=list(rows), crawl_depth=depth, max_pages=pages, pages_scanned=scanned)


def urls(items):
    return sorted(i["url"] for i in items)


def test_all_categories():
    old = scan(row("/ok", "Working"), row("/will-break", "Working"), row("/fixed", "Broken", status=404),
               row("/stays", "Broken", status=404), row("/removed", "Broken"), row("/rate", "Unknown"),
               row("/was-redirect", "Redirected"), row("/flaky", "Inaccessible"))
    new = scan(row("/ok", "Working"), row("/will-break", "Broken", status=500), row("/fixed", "Working", status=200),
               row("/stays", "Broken", status=404), row("/brand-new-bad", "Broken"), row("/rate", "Broken"),
               row("/new-redirect", "Redirected"), row("/was-redirect", "Redirected"), row("/flaky", "Working"),
               row("/started-redirecting", "Redirected"))
    # /started-redirecting and /new-redirect were not in the old scan; make one an existing link that now redirects
    old.results.append(row("/started-redirecting", "Working"))
    result = compare_scans(new, old)

    assert urls(result["newly_broken"]) == ["/brand-new-bad", "/rate", "/will-break"]
    assert urls(result["fixed"]) == ["/fixed", "/flaky"]
    assert urls(result["still_broken"]) == ["/stays"]
    assert urls(result["new_redirects"]) == ["/new-redirect", "/started-redirecting"]
    assert urls(result["no_longer_found"]) == ["/removed"]
    assert "warning" not in result
    brand_new = next(i for i in result["newly_broken"] if i["url"] == "/brand-new-bad")
    assert brand_new["previous_classification"] is None
    assert next(i for i in result["newly_broken"] if i["url"] == "/will-break")["previous_classification"] == "Working"


def test_unknown_403_429_never_counts_as_broken_or_fixed():
    result = compare_scans(scan(row("/x", "Unknown")), scan(row("/x", "Working")))
    assert not any(result[k] for k in ("newly_broken", "fixed", "still_broken", "new_redirects"))
    result = compare_scans(scan(row("/x", "Unknown")), scan(row("/x", "Broken")))
    assert urls(result["fixed"]) == ["/x"]


def test_resource_types_are_compared_separately():
    old = scan(row("/pic.png", "Working", kind="Image"))
    new = scan(row("/pic.png", "Broken", kind="Image"), row("/pic.png", "Working", kind="Link"))
    result = compare_scans(new, old)
    assert [(i["url"], i["resource_type"]) for i in result["newly_broken"]] == [("/pic.png", "Image")]


def test_warning_when_scan_coverage_differs():
    result = compare_scans(scan(depth=0, scanned=1), scan(depth=2, scanned=7))
    assert "different crawl settings" in result["warning"] and "7 page(s)" in result["warning"]
