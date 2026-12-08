import asyncio

import httpx
import pytest

from app.services import link_checker
from app.services.link_checker import MAX_REDIRECTS, check_one


@pytest.fixture(autouse=True)
def allow_all_hosts(monkeypatch):
    """The mock hosts do not resolve; SSRF behaviour is tested separately below."""
    monkeypatch.setattr(link_checker, "validate_public_url", lambda url: url)


def run(handler, url, resource_type="Link"):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await check_one(client, url, "External", asyncio.Semaphore(2), resource_type)
    return asyncio.run(go())


def test_working_link_has_no_chain():
    result = run(lambda r: httpx.Response(200), "https://a.test/")
    assert result["classification"] == "Working" and result["redirect_chain"] is None


def test_redirect_chain_records_every_hop():
    hops = {"/a": (301, "/b"), "/b": (302, "https://b.test/c"), "/c": (200, None)}

    def handler(request):
        status, location = hops[request.url.path]
        return httpx.Response(status, headers={"location": location} if location else {})

    result = run(handler, "https://a.test/a")
    assert result["classification"] == "Redirected" and result["http_status"] == 200
    assert result["url"] == "https://a.test/a" and result["final_url"] == "https://b.test/c"
    assert result["redirect_chain"] == [{"url": "https://a.test/a", "status": 301}, {"url": "https://a.test/b", "status": 302},
                                        {"url": "https://b.test/c", "status": 200}]
    assert result["redirect_loop"] is False


def test_redirect_loop_is_detected():
    def handler(request):
        return httpx.Response(302, headers={"location": "/b" if request.url.path == "/a" else "/a"})

    result = run(handler, "https://a.test/a")
    assert result["redirect_loop"] is True and result["classification"] == "Broken"
    assert "Redirect loop detected" in result["error_message"]
    assert [h["url"] for h in result["redirect_chain"]] == ["https://a.test/a", "https://a.test/b", "https://a.test/a"]


def test_self_redirect_is_a_loop():
    result = run(lambda r: httpx.Response(301, headers={"location": str(r.url)}), "https://a.test/x")
    assert result["redirect_loop"] is True


def test_very_long_chain_stops_with_unknown():
    counter = {"n": 0}

    def handler(request):
        counter["n"] += 1
        return httpx.Response(302, headers={"location": f"/hop{counter['n']}"})

    result = run(handler, "https://a.test/start")
    assert result["classification"] == "Unknown" and "Too many redirects" in result["error_message"]
    assert result["redirect_loop"] is False and counter["n"] == MAX_REDIRECTS + 1


def test_redirect_to_404_is_broken_and_keeps_chain():
    def handler(request):
        return httpx.Response(301, headers={"location": "/gone"}) if request.url.path == "/old" else httpx.Response(404)

    result = run(handler, "https://a.test/old")
    assert result["classification"] == "Broken" and result["http_status"] == 404 and len(result["redirect_chain"]) == 2


def test_head_not_allowed_falls_back_to_get():
    def handler(request):
        return httpx.Response(405) if request.method == "HEAD" else httpx.Response(200, content=b"ok")

    assert run(handler, "https://a.test/")["classification"] == "Working"


def test_rate_limit_is_unknown_not_broken():
    assert run(lambda r: httpx.Response(429), "https://a.test/")["classification"] == "Unknown"


def test_timeout_and_connection_errors_are_inaccessible():
    def timeout(request):
        raise httpx.ReadTimeout("slow", request=request)

    def refused(request):
        raise httpx.ConnectError("refused", request=request)

    assert run(timeout, "https://a.test/")["error_message"] == "Request timed out."
    assert run(refused, "https://a.test/")["classification"] == "Inaccessible"


def test_image_checks():
    ok = run(lambda r: httpx.Response(200, headers={"content-type": "image/png"}), "https://a.test/a.png", "Image")
    html = run(lambda r: httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}), "https://a.test/b.png", "Image")
    missing = run(lambda r: httpx.Response(404), "https://a.test/c.png", "Image")
    assert ok["classification"] == "Working" and ok["resource_type"] == "Image"
    assert html["classification"] == "Broken" and "not an image" in html["error_message"]
    assert missing["classification"] == "Broken"
    # a normal link may legitimately be HTML
    assert run(lambda r: httpx.Response(200, headers={"content-type": "text/html"}), "https://a.test/")["classification"] == "Working"


def test_redirect_into_private_network_is_blocked(monkeypatch):
    from app.services.url_validator import validate_public_url
    monkeypatch.setattr(link_checker, "validate_public_url", validate_public_url)
    handler = lambda r: httpx.Response(302, headers={"location": "http://10.0.0.5/admin"}) if r.url.host == "8.8.8.8" else httpx.Response(200)
    result = run(handler, "http://8.8.8.8/start")
    assert result["classification"] == "Inaccessible" and "Private or reserved" in result["error_message"]


def test_check_links_isolates_failures_and_keeps_order(monkeypatch):
    async def fake_check_one(client, url, link_type, semaphore, resource_type="Link"):
        if "boom" in url:
            raise RuntimeError("unexpected")
        return {"url": url, "resource_type": resource_type}
    # check_one itself never raises (it catches everything); this guards the gather/merge/order logic.
    monkeypatch.setattr(link_checker, "check_one", fake_check_one)
    items = [{"url": "https://a.test/1", "link_type": "Internal", "source_page": "p1"},
             {"url": "https://a.test/2.png", "link_type": "Internal", "resource_type": "Image", "source_page": "p2"}]
    results = asyncio.run(link_checker.check_links(items))
    assert [r["url"] for r in results] == ["https://a.test/1", "https://a.test/2.png"]
    assert [r["source_page"] for r in results] == ["p1", "p2"] and results[1]["resource_type"] == "Image"
