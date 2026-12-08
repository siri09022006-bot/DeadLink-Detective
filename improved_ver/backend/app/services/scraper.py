"""Extracts links, images and anchor information from one HTML page."""
from dataclasses import dataclass, field
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup

IGNORED_SCHEMES = {"mailto", "tel", "javascript", "data", "blob", "sms", "ftp", "file"}


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().rstrip(".")


def _absolute_http_url(raw: str, base_url: str) -> str | None:
    """Resolve `raw` against `base_url`; return None for non-HTTP(S) or host-less results."""
    raw = raw.strip()
    if not raw or urlsplit(raw).scheme.lower() in IGNORED_SCHEMES:
        return None
    absolute = urljoin(base_url, raw)
    parts = urlsplit(absolute)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        return None
    return absolute


def _links(soup: BeautifulSoup, base_url: str) -> list[dict[str, str]]:
    base_host = _host(base_url)
    found: dict[str, dict[str, str]] = {}
    for anchor in soup.find_all("a", href=True):
        absolute = _absolute_http_url(anchor.get("href", ""), base_url)
        if not absolute:
            continue
        absolute, _fragment = urldefrag(absolute)
        found.setdefault(absolute, {"url": absolute, "link_type": "Internal" if _host(absolute) == base_host else "External"})
    return list(found.values())


def _images(soup: BeautifulSoup, base_url: str) -> list[dict[str, str]]:
    """<img> sources (falls back to data-src for lazy-loaded images; inline data: images are skipped)."""
    base_host = _host(base_url)
    found: dict[str, dict[str, str]] = {}
    for image in soup.find_all("img"):
        raw = (image.get("src") or "").strip()
        if not raw or raw.lower().startswith("data:"):
            raw = (image.get("data-src") or "").strip()
        absolute = _absolute_http_url(raw, base_url) if raw else None
        if not absolute:
            continue
        absolute, _fragment = urldefrag(absolute)
        found.setdefault(absolute, {"url": absolute, "link_type": "Internal" if _host(absolute) == base_host else "External"})
    return list(found.values())


def _anchor_refs(soup: BeautifulSoup, base_url: str) -> list[tuple[str, str]]:
    """Internal links that carry a #fragment, as (target_url_without_fragment, fragment)."""
    base_host = _host(base_url)
    refs: dict[tuple[str, str], None] = {}
    for anchor in soup.find_all("a", href=True):
        absolute = _absolute_http_url(anchor.get("href", ""), base_url)
        if not absolute:
            continue
        target, fragment = urldefrag(absolute)
        # "#" and "#top" are always valid per the HTML spec; "#/route" and "#!/route" are client-side routers.
        if not fragment or fragment.lower() == "top" or fragment.startswith(("/", "!")):
            continue
        if _host(target) != base_host:
            continue
        refs[(target, fragment)] = None
    return list(refs)


def _ids(soup: BeautifulSoup) -> set[str]:
    """Every value an in-page link can jump to: id="..." on any tag and <a name="...">."""
    ids = {str(tag["id"]) for tag in soup.find_all(id=True)}
    ids.update(str(tag["name"]) for tag in soup.find_all("a", attrs={"name": True}))
    return ids


@dataclass
class PageData:
    url: str
    links: list[dict[str, str]] = field(default_factory=list)
    images: list[dict[str, str]] = field(default_factory=list)
    anchor_refs: list[tuple[str, str]] = field(default_factory=list)
    ids: set[str] = field(default_factory=set)


def parse_page(html: str, page_url: str) -> PageData:
    """Parse the HTML once and return everything the crawler needs from this page."""
    soup = BeautifulSoup(html, "html.parser")
    return PageData(url=page_url, links=_links(soup, page_url), images=_images(soup, page_url),
                    anchor_refs=_anchor_refs(soup, page_url), ids=_ids(soup))


def extract_links(html: str, base_url: str) -> list[dict[str, str]]:
    """Original MVP helper, kept unchanged for callers and tests."""
    return _links(BeautifulSoup(html, "html.parser"), base_url)


def anchor_exists(fragment: str, ids: set[str]) -> bool:
    return fragment in ids or unquote(fragment) in ids
