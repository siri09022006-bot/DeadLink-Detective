import asyncio

import httpx
import pytest
from fastapi import HTTPException

from app.services.crawler import crawl_site, looks_like_page, normalize_url


def make_site(pages: dict[str, str]):
    calls = []

    async def fetch(url):
        calls.append(url)
        if url in pages:
            return pages[url], url
        raise HTTPException(status_code=422, detail="The webpage returned HTTP 404.")
    return fetch, calls


def crawl(pages, depth, limit, start="https://s.test/"):
    fetch, calls = make_site(pages)
    return asyncio.run(crawl_site(start, depth, limit, fetch)), calls


SITE = {
    "https://s.test/": '<a href="/a">a</a><a href="/b">b</a><a href="https://x.test/">ext</a><a href="/doc.pdf">pdf</a>',
    "https://s.test/a": '<a href="/">home</a><a href="/c">c</a><img src="/a.png">',
    "https://s.test/b": '<a href="/a">a</a><a href="/b">self</a>',
    "https://s.test/c": '<a href="/d">d</a>',
    "https://s.test/d": "<p>deep</p>",
}


def test_depth_zero_scans_only_the_start_page():
    result, calls = crawl(SITE, 0, 10)
    assert calls == ["https://s.test/"] and result.pages_scanned == 1
    assert result.pages_discovered == 3  # "/", "/a", "/b" (the pdf is not a page)


def test_depth_limits_how_far_the_crawl_goes():
    one, _ = crawl(SITE, 1, 10)
    two, _ = crawl(SITE, 2, 10)
    three, _ = crawl(SITE, 3, 10)
    assert (one.pages_scanned, two.pages_scanned, three.pages_scanned) == (3, 4, 5)
    assert three.pages_discovered == 5


def test_max_pages_is_a_hard_cap_and_discovered_can_exceed_scanned():
    result, calls = crawl(SITE, 3, 2)
    assert result.pages_scanned == 2 and len(calls) == 2
    assert result.pages_discovered > result.pages_scanned


def test_cycles_do_not_cause_duplicate_fetches():
    cycle = {"https://s.test/": '<a href="/a">a</a>', "https://s.test/a": '<a href="/">back</a><a href="/a#x">self</a><a href="/A/../a">x</a>'}
    result, calls = crawl(cycle, 3, 50)
    assert sorted(calls) == ["https://s.test/", "https://s.test/a"] and result.pages_scanned == 2


def test_links_and_images_are_deduplicated_across_pages_with_source_page():
    result, _ = crawl(SITE, 1, 10)
    urls = [link["url"] for link in result.links]
    assert len(urls) == len(set(urls))
    assert "https://x.test/" in urls and "https://s.test/doc.pdf" in urls
    assert next(l for l in result.links if l["url"] == "https://s.test/c")["source_page"] == "https://s.test/a"
    assert [(i["url"], i["source_page"]) for i in result.images] == [("https://s.test/a.png", "https://s.test/a")]


def test_failing_subpage_is_skipped_and_crawl_continues():
    pages = {"https://s.test/": '<a href="/missing">m</a><a href="/ok">ok</a>', "https://s.test/ok": "<p>fine</p>"}
    result, calls = crawl(pages, 1, 10)
    assert result.pages_scanned == 2 and "https://s.test/missing" in calls
    assert "https://s.test/missing" in [l["url"] for l in result.links]  # still reported as a link to check


def test_start_page_failure_is_raised():
    with pytest.raises(HTTPException):
        crawl({}, 1, 10)

    async def timeout(url):
        raise httpx.ReadTimeout("slow")
    with pytest.raises(HTTPException) as err:
        asyncio.run(crawl_site("https://s.test/", 1, 5, timeout))
    assert err.value.status_code == 504


def test_redirect_to_offsite_or_scanned_page_is_not_scanned_twice():
    pages = {"https://s.test/": '<a href="/old">o</a><a href="/away">a</a>', "https://s.test/old": "x"}

    async def fetch(url):
        if url == "https://s.test/old":
            return "<p>moved</p>", "https://s.test/"      # redirected back to the already-scanned start page
        if url == "https://s.test/away":
            return "<p>elsewhere</p>", "https://other.test/"  # redirected off-site
        return pages[url], url
    result = asyncio.run(crawl_site("https://s.test/", 1, 10, fetch))
    assert result.pages_scanned == 1


def test_broken_anchor_detection_across_scanned_pages():
    pages = {
        "https://s.test/": '<h1 id="top-section">t</h1><a href="#top-section">ok</a><a href="#nope">bad</a>'
                           '<a href="/b#real">ok2</a><a href="/b#ghost">bad2</a><a href="/unscanned#x">skipped</a>',
        "https://s.test/b": '<div id="real"></div><a href="/#top-section">ok3</a><a href="/#nowhere">bad3</a>',
    }
    result, _ = crawl(pages, 1, 10)
    broken = {a["url"]: a["source_page"] for a in result.broken_anchors}
    assert broken == {"https://s.test/#nope": "https://s.test/", "https://s.test/b#ghost": "https://s.test/",
                      "https://s.test/#nowhere": "https://s.test/b"}
    # 2 distinct valid ("/#top-section" is referenced twice but counted once) + 3 broken; the unscanned target cannot be verified
    assert result.anchors_checked == 5
    assert all(a["resource_type"] == "Anchor" and a["classification"] == "Broken" for a in result.broken_anchors)


def test_normalize_and_page_detection():
    assert normalize_url("HTTP://Example.COM:80/a#frag") == "http://example.com/a"
    assert normalize_url("https://example.com") == "https://example.com/"
    assert normalize_url("https://example.com/a?x=1") != normalize_url("https://example.com/a")
    assert looks_like_page("https://e.com/about") and not looks_like_page("https://e.com/file.PDF")
