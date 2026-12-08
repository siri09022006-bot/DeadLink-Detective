"""Compares two scans of the same site. Pure functions: no database or network access."""
from .link_checker import FAILING


def _key(row) -> tuple[str, str]:
    return (row.resource_type or "Link", row.url)


def _item(current=None, previous=None) -> dict:
    row = current or previous
    return {"url": row.url, "resource_type": row.resource_type or "Link", "source_page": row.source_page,
            "classification": current.classification if current else None,
            "previous_classification": previous.classification if previous else None,
            "http_status": row.http_status if current else None,
            "final_url": current.final_url if current else None,
            "error_message": row.error_message if current else None}


def compare_scans(current, previous) -> dict:
    """Group the differences between `previous` (older) and `current` (newer) scan.

    "Broken" means classification Broken or Inaccessible. 403/429 ("Unknown") never count as broken.
      newly_broken    failing now; was OK before, or was not on the page before
      fixed           failed before; present now and no longer failing
      still_broken    failing in both scans
      new_redirects   redirects now; did not redirect before (or was not found before)
      no_longer_found failed before; not found in the current scan (removed from the site, or outside the crawl)
    """
    before = {_key(row): row for row in previous.results}
    now = {_key(row): row for row in current.results}
    out = {"newly_broken": [], "fixed": [], "still_broken": [], "new_redirects": [], "no_longer_found": []}

    for key, row in now.items():
        old = before.get(key)
        failing_now = row.classification in FAILING
        failed_before = old is not None and old.classification in FAILING
        if failing_now and failed_before:
            out["still_broken"].append(_item(row, old))
        elif failing_now:
            out["newly_broken"].append(_item(row, old))
        elif failed_before:
            out["fixed"].append(_item(row, old))
        if row.classification == "Redirected" and (old is None or old.classification != "Redirected"):
            out["new_redirects"].append(_item(row, old))
    for key, old in before.items():
        if key not in now and old.classification in FAILING:
            out["no_longer_found"].append(_item(None, old))

    warnings = []
    if (current.crawl_depth, current.max_pages) != (previous.crawl_depth, previous.max_pages):
        warnings.append(f"The scans used different crawl settings (depth {previous.crawl_depth} / {previous.max_pages} pages "
                        f"before, depth {current.crawl_depth} / {current.max_pages} pages now).")
    if current.pages_scanned != previous.pages_scanned:
        warnings.append(f"{previous.pages_scanned} page(s) were scanned before and {current.pages_scanned} now.")
    if warnings:
        out["warning"] = " ".join(warnings) + " Some differences may reflect coverage rather than real changes."
    return out
