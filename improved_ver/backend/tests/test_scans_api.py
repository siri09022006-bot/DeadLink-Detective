import os

os.environ["DATABASE_URL"] = "sqlite://"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.main import app
from app.routes import scans as scans_route


def test_scan_is_saved_listed_and_deleted(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    async def fake_fetch_page(url):
        return "<html><a href='/about'>About</a></html>", url

    async def fake_check_links(links):
        return [{"url": links[0]["url"], "link_type": "Internal", "http_status": 200,
                 "classification": "Working", "final_url": links[0]["url"], "error_message": None}]

    app.dependency_overrides[scans_route.get_db] = override_get_db
    monkeypatch.setattr(scans_route, "validate_public_url", lambda url: url)
    monkeypatch.setattr(scans_route, "fetch_page", fake_fetch_page)
    monkeypatch.setattr(scans_route, "check_links", fake_check_links)
    try:
        with TestClient(app) as client:
            response = client.post("/api/scans", json={"url": "https://example.com"})
            assert response.status_code == 201
            report = response.json()
            assert report["total_links"] == 1
            assert report["working_count"] == 1
            assert report["results"][0]["url"] == "https://example.com/about"

            history = client.get("/api/scans")
            assert history.status_code == 200
            assert len(history.json()) == 1
            scan_id = report["scan_id"]
            assert client.get(f"/api/scans/{scan_id}").status_code == 200
            assert client.delete(f"/api/scans/{scan_id}").status_code == 204
            assert client.get(f"/api/scans/{scan_id}").status_code == 404
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
