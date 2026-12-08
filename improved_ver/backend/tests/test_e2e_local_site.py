"""End-to-end test against a real HTTP server on 127.0.0.1 (no mocked network code).

The SSRF validator rightly blocks loopback addresses, so these tests switch it off ONLY for the
duration of the test; `test_ssrf_protection_still_blocks_loopback` proves the real validator is active
by default. The server behaviour can be changed between scans to exercise the comparison feature.
"""
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.main import app
from app.routes import scans as scans_route
from app.services import fetcher, link_checker

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 16
state = {"missing_is_fixed": False}


def html(body):
    return ("<html><body>" + body + "</body></html>").encode()


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep test output quiet
        pass

    def respond(self, status, body=b"", content_type="text/html", location=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if location:
            self.send_header("Location", location)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_any(self):
        path = self.path
        dead = self.server.dead_port
        if path == "/":
            self.respond(200, html(
                '<h1 id="intro">Home</h1><a href="#intro">ok anchor</a><a href="#missing-section">bad anchor</a>'
                '<a href="/ok">ok</a><a href="/moved">moved</a><a href="/chain1">chain</a><a href="/loop-a">loop</a>'
                '<a href="/missing">missing</a><a href="/page2">page 2</a>'
                f'<a href="http://127.0.0.1:{dead}/nobody-home">dead host</a><a href="http://localhost:{self.server.server_port}/ok">external</a>'
                '<img src="/img/ok.png"><img src="/img/missing.png"><img src="/img/fake.png">'))
        elif path == "/page2":
            self.respond(200, html('<a href="/">home</a><a href="/page3">p3</a><a href="/#nope">bad cross-page anchor</a><a href="/#intro">fine</a>'))
        elif path == "/page3":
            self.respond(200, html('<a href="/page2">back</a><img src="/img/ok.png">'))
        elif path == "/ok":
            self.respond(200, html("fine"))
        elif path == "/moved":
            self.respond(301, location="/ok")
        elif path == "/chain1":
            self.respond(301, location="/chain2")
        elif path == "/chain2":
            self.respond(302, location="/ok")
        elif path == "/loop-a":
            self.respond(302, location="/loop-b")
        elif path == "/loop-b":
            self.respond(302, location="/loop-a")
        elif path == "/missing":
            self.respond(200 if state["missing_is_fixed"] else 404, html("gone"))
        elif path == "/img/ok.png":
            self.respond(200, PNG, "image/png")
        elif path == "/img/fake.png":
            self.respond(200, html("not an image"), "text/html")
        else:
            self.respond(404, html("not found"))

    do_GET = do_HEAD = handle_any


@pytest.fixture()
def server():
    with socket.socket() as probe:  # a port nobody is listening on
        probe.bind(("127.0.0.1", 0))
        dead_port = probe.getsockname()[1]
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    httpd.dead_port = dead_port
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    state["missing_is_fixed"] = False
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[scans_route.get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture()
def allow_loopback(monkeypatch):
    for module in (scans_route, fetcher, link_checker):
        monkeypatch.setattr(module, "validate_public_url", lambda url: url)


def by_url(report):
    return {(r["resource_type"], r["url"]): r for r in report["results"]}


def test_full_crawl_against_a_real_site(client, server, allow_loopback):
    response = client.post("/api/scans", json={"url": server + "/", "max_depth": 2, "max_pages": 10})
    assert response.status_code == 201, response.text
    report = response.json()
    rows = by_url(report)

    # Scanned pages: /, /ok, /page2 (depth 1) and /page3 (depth 2). /moved and /chain1 redirect to the already
    # scanned /ok, /loop-a and /missing do not return a page, and the cycle / -> /page2 -> / is not repeated.
    # Discovered = 9: the 4 scanned + /moved, /chain1, /loop-a, /missing + the "dead host" link (same hostname,
    # other port, which the MVP's host-only rule treats as internal; fetching it fails and is skipped).
    assert report["pages_scanned"] == 4 and report["pages_discovered"] == 9 and report["crawl_depth"] == 2

    assert rows[("Link", server + "/ok")]["classification"] == "Working"
    moved = rows[("Link", server + "/moved")]
    assert moved["classification"] == "Redirected" and moved["final_url"] == server + "/ok"
    assert [h["status"] for h in moved["redirect_chain"]] == [301, 200]

    chain = rows[("Link", server + "/chain1")]
    assert [h["url"].replace(server, "") for h in chain["redirect_chain"]] == ["/chain1", "/chain2", "/ok"]
    assert [h["status"] for h in chain["redirect_chain"]] == [301, 302, 200]

    loop = rows[("Link", server + "/loop-a")]
    assert loop["redirect_loop"] is True and loop["classification"] == "Broken" and "loop" in loop["error_message"].lower()

    assert rows[("Link", server + "/missing")]["classification"] == "Broken"
    assert rows[("Link", server + "/missing")]["http_status"] == 404
    assert rows[("Link", server + "/page3")]["source_page"] == server + "/page2"
    dead = next(r for (kind, url), r in rows.items() if "nobody-home" in url)
    assert dead["classification"] == "Inaccessible" and dead["http_status"] is None  # connection refused, scan survived
    assert next(r for (k, u), r in rows.items() if u.startswith("http://localhost")) ["link_type"] == "External"

    # images
    assert rows[("Image", server + "/img/ok.png")]["classification"] == "Working"
    assert rows[("Image", server + "/img/missing.png")]["classification"] == "Broken"
    assert "not an image" in rows[("Image", server + "/img/fake.png")]["error_message"]
    assert (report["images_checked"], report["broken_images"]) == (3, 2)

    # anchors: #intro is fine; #missing-section on / and #nope (from /page2 -> /) are broken
    broken_anchors = sorted(url.replace(server, "") for (kind, url) in rows if kind == "Anchor")
    assert broken_anchors == ["/#missing-section", "/#nope"]
    assert report["broken_anchors"] == 2


def test_depth_zero_matches_the_single_page_mvp(client, server, allow_loopback):
    report = client.post("/api/scans", json={"url": server + "/", "max_depth": 0}).json()
    assert report["pages_scanned"] == 1
    assert ("Link", server + "/page3") not in by_url(report)  # page 3 was never fetched, so its links were never seen


def test_comparison_between_two_real_scans(client, server, allow_loopback):
    first = client.post("/api/scans", json={"url": server + "/", "max_depth": 1}).json()
    state["missing_is_fixed"] = True
    second = client.post("/api/scans", json={"url": server + "/", "max_depth": 1}).json()
    result = client.get(f"/api/scans/{second['scan_id']}/compare").json()

    assert result["previous_scan_id"] == first["scan_id"]
    # /missing is now a real page, so the second crawl scanned one more page; the comparison says so
    assert (first["pages_scanned"], second["pages_scanned"]) == (3, 4) and "3 page(s) were scanned before and 4 now" in result["warning"]
    assert [i["url"] for i in result["fixed"]] == [server + "/missing"]
    still = {i["url"].replace(server, "") for i in result["still_broken"]}
    assert {"/loop-a", "/img/missing.png", "/#missing-section"} <= still and "/missing" not in still
    assert result["newly_broken"] == [] and result["new_redirects"] == []


def test_unreachable_start_page_returns_a_clean_error(client, allow_loopback):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    response = client.post("/api/scans", json={"url": f"http://127.0.0.1:{port}/"})
    assert response.status_code == 502 and "could not be fetched" in response.json()["detail"]


def test_ssrf_protection_still_blocks_loopback(client, server):
    """No allow_loopback fixture here: the real validator must reject the scan."""
    response = client.post("/api/scans", json={"url": server + "/"})
    assert response.status_code == 400 and "Private or reserved" in response.json()["detail"]
