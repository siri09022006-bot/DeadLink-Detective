import socket

import pytest
from fastapi import HTTPException

from app.services.link_checker import classify_status
from app.services.scraper import extract_links
from app.services.url_validator import validate_public_url


def test_extract_links_normalizes_deduplicates_and_filters_schemes():
    html = """
    <a href="/guide#top">guide</a>
    <a href="https://example.com/guide#bottom">duplicate after fragment removal</a>
    <a href="mailto:hello@example.com">email</a>
    <a href="javascript:void(0)">script</a>
    <a href="https://other.example/page">external</a>
    <a href="">empty</a>
    """

    links = extract_links(html, "https://example.com/start")

    assert links == [
        {"url": "https://example.com/guide", "link_type": "Internal"},
        {"url": "https://other.example/page", "link_type": "External"},
    ]


def test_status_classification_keeps_rate_limits_uncertain():
    assert classify_status(200) == "Working"
    assert classify_status(204, redirected=True) == "Redirected"
    assert classify_status(404) == "Broken"
    assert classify_status(503) == "Broken"
    assert classify_status(403) == "Unknown"
    assert classify_status(429) == "Unknown"
    assert classify_status(302) == "Unknown"


def test_url_validator_rejects_private_resolved_address(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.8", 443))])

    with pytest.raises(HTTPException) as error:
        validate_public_url("https://internal.example")
    assert "Private or reserved" in error.value.detail


def test_url_validator_rejects_non_http_schemes():
    with pytest.raises(HTTPException) as error:
        validate_public_url("file:///etc/passwd")
    assert "HTTP or HTTPS" in error.value.detail
