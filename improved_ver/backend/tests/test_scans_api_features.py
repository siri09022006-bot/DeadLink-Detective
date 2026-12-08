import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.main import app
from app.routes import scans as scans_route


@pytest.fixture()
def client(monkeypatch):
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
    monkeypatch.setattr(scans_route, "validate_public_url", lambda url: url)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def install_fake_site(monkeypatch, pages, link_results):
    """pages: url -> html. link_results: url -> dict of overrides for the checker result."""
    async def fetch(url):
        return pages[url], url

    async def check(items):
        out = []
        for item in items:
            base = {"url": item["url"], "link_type": item["link_type"], "resource_type": item.get("resource_type", "Link"),
                    "http_status": 200, "classification": "Working", "final_url": item["url"], "error_message": None,
                    "redirect_chain": None, "redirect_loop": False, "source_page": item.get("source_page")}
            out.append({**base, **link_results.get(item["url"], {})})
        return out

    monkeypatch.setattr(scans_route, "fetch_page", fetch)
    monkeypatch.setattr(scans_route, "check_links", check)


PAGES = {"https://s.test/": '<a href="/a">a</a><a href="/old">o</a><a href="#gone">g</a><img src="/logo.png"><img src="/bad.png">',
         "https://s.test/a": '<a href="/">home</a>'}


def test_crawl_settings_counts_images_anchors_and_redirect_chain_are_saved(client, monkeypatch):
    chain = [{"url": "https://s.test/old", "status": 301}, {"url": "https://s.test/new", "status": 200}]
    install_fake_site(monkeypatch, PAGES, {
        "https://s.test/old": {"classification": "Redirected", "final_url": "https://s.test/new", "redirect_chain": chain},
        "https://s.test/bad.png": {"classification": "Broken", "http_status": 404}})
    report = client.post("/api/scans", json={"url": "https://s.test/", "max_depth": 1, "max_pages": 5}).json()

    assert (report["crawl_depth"], report["max_pages"], report["pages_scanned"], report["pages_discovered"]) == (1, 5, 2, 3)
    assert report["total_links"] == 3 and report["redirected_count"] == 1 and report["working_count"] == 2  # links only: /a, /old, / (images/anchors excluded)
    assert (report["images_checked"], report["broken_images"], report["anchors_checked"], report["broken_anchors"]) == (2, 1, 1, 1)
    by_url = {r["url"]: r for r in report["results"]}
    assert by_url["https://s.test/old"]["redirect_chain"] == chain
    assert by_url["https://s.test/bad.png"]["resource_type"] == "Image"
    anchor = by_url["https://s.test/#gone"]
    assert anchor["resource_type"] == "Anchor" and anchor["classification"] == "Broken" and anchor["source_page"] == "https://s.test/"
    assert by_url["https://s.test/a"]["source_page"] == "https://s.test/"

    stored = client.get(f"/api/scans/{report['scan_id']}").json()
    assert stored["results"] == report["results"]


def test_default_request_scans_a_single_page(client, monkeypatch):
    install_fake_site(monkeypatch, PAGES, {})
    report = client.post("/api/scans", json={"url": "https://s.test/"}).json()
    assert report["pages_scanned"] == 1 and report["crawl_depth"] == 0


@pytest.mark.parametrize("body", [{"max_depth": 4}, {"max_depth": -1}, {"max_pages": 0}, {"max_pages": 51}])
def test_crawl_limits_are_validated(client, monkeypatch, body):
    install_fake_site(monkeypatch, PAGES, {})
    assert client.post("/api/scans", json={"url": "https://s.test/", **body}).status_code == 422


def test_history_list_is_lightweight_but_report_has_results(client, monkeypatch):
    install_fake_site(monkeypatch, PAGES, {})
    client.post("/api/scans", json={"url": "https://s.test/"})
    listed = client.get("/api/scans").json()
    assert "results" not in listed[0] and listed[0]["total_links"] == 3 and "pages_scanned" in listed[0]


def test_compare_endpoint_default_and_explicit_baseline(client, monkeypatch):
    install_fake_site(monkeypatch, PAGES, {"https://s.test/a": {"classification": "Broken", "http_status": 404},
                                           "https://s.test/old": {"classification": "Broken", "http_status": 404}})
    first = client.post("/api/scans", json={"url": "https://s.test/"}).json()
    install_fake_site(monkeypatch, PAGES, {"https://s.test/old": {"classification": "Broken", "http_status": 404},
                                           "https://s.test/bad.png": {"classification": "Broken", "http_status": 404},
                                           "https://s.test/logo.png": {"classification": "Redirected"}})
    second = client.post("/api/scans", json={"url": "https://s.test/"}).json()

    result = client.get(f"/api/scans/{second['scan_id']}/compare").json()
    assert result["previous_scan_id"] == first["scan_id"] and result["warning"] is None
    assert [i["url"] for i in result["fixed"]] == ["https://s.test/a"]
    # the broken #gone anchor exists in both scans, so it is (correctly) still broken
    assert sorted(i["url"] for i in result["still_broken"]) == ["https://s.test/#gone", "https://s.test/old"]
    assert [i["url"] for i in result["newly_broken"]] == ["https://s.test/bad.png"]
    assert [i["url"] for i in result["new_redirects"]] == ["https://s.test/logo.png"]
    assert client.get(f"/api/scans/{second['scan_id']}/compare?previous_id={first['scan_id']}").json() == result


def test_compare_edge_cases(client, monkeypatch):
    install_fake_site(monkeypatch, PAGES, {})
    only = client.post("/api/scans", json={"url": "https://s.test/"}).json()["scan_id"]
    none_before = client.get(f"/api/scans/{only}/compare")
    assert none_before.status_code == 200 and none_before.json()["previous_scan_id"] is None
    assert client.get(f"/api/scans/{only}/compare?previous_id={only}").status_code == 400
    assert client.get(f"/api/scans/{only}/compare?previous_id=999").status_code == 404
    assert client.get("/api/scans/999/compare").status_code == 404


def test_csv_export_keeps_original_columns_and_adds_new_ones(client, monkeypatch):
    chain = [{"url": "https://s.test/old", "status": 301}, {"url": "https://s.test/new", "status": 200}]
    install_fake_site(monkeypatch, PAGES, {"https://s.test/old": {"classification": "Redirected", "redirect_chain": chain}})
    scan_id = client.post("/api/scans", json={"url": "https://s.test/"}).json()["scan_id"]
    text = client.get(f"/api/scans/{scan_id}/export").text.lstrip("\ufeff")
    header = text.splitlines()[0]
    assert header.startswith("Original URL,Extracted hyperlink,Link type,HTTP status,Classification,Final URL,Error details,")
    assert header.endswith("Resource type,Found on page,Redirect chain,Redirect loop")
    assert "https://s.test/old [301] -> https://s.test/new [200]" in text
