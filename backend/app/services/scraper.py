from urllib.parse import urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup

IGNORED_SCHEMES = {"mailto", "tel", "javascript", "data", "blob", "sms", "ftp", "file"}


def extract_links(html: str, base_url: str) -> list[dict[str, str]]:
    base_host = (urlsplit(base_url).hostname or "").lower().rstrip(".")
    found: dict[str, dict[str, str]] = {}
    for anchor in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        raw = anchor.get("href", "").strip()
        if not raw:
            continue
        if urlsplit(raw).scheme.lower() in IGNORED_SCHEMES:
            continue
        absolute, _fragment = urldefrag(urljoin(base_url, raw))
        parts = urlsplit(absolute)
        if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
            continue
        host = parts.hostname.lower().rstrip(".")
        found.setdefault(absolute, {"url": absolute, "link_type": "Internal" if host == base_host else "External"})
    return list(found.values())
