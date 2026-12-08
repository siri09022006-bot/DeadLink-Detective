"""Breadth-first crawler that stays on the submitted site.

How it avoids loops and runaway crawls:
  * `seen` holds the normalised URL of every page already queued or fetched, so a page is never
    queued twice (A -> B -> A stops immediately).
  * `max_depth` limits how many link-hops away from the start page we go.
  * `max_pages` is a hard cap on pages fetched, whatever the site looks like.
  * Only pages on the same host as the start page are fetched (external links are only *checked*).
A page that fails to download is skipped and the crawl carries on.
"""
import asyncio
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

import httpx
from fastapi import HTTPException

from .scraper import PageData, anchor_exists, parse_page

PAGE_CONCURRENCY = 5
# Links to these file types are still checked as links, but never fetched/parsed as pages.
NON_PAGE_EXTENSIONS = {
    ".pdf", ".zip", ".gz", ".tar", ".rar", ".7z", ".exe", ".dmg", ".msi", ".doc", ".docx", ".xls", ".xlsx",
    ".ppt", ".pptx", ".csv", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".bmp", ".mp3", ".mp4",
    ".avi", ".mov", ".wav", ".css", ".js", ".json", ".xml", ".txt", ".woff", ".woff2", ".ttf",
}


def normalize_url(url: str) -> str:
    """Canonical form used only for comparing URLs: lowercase scheme/host, no fragment, no default port, '/' path."""
    try:
        parts = urlsplit(url)
        scheme, host = parts.scheme.lower(), (parts.hostname or "").lower().rstrip(".")
        if ":" in host:
            host = f"[{host}]"
        port = parts.port
        netloc = host if port in (None, 80 if scheme == "http" else 443) else f"{host}:{port}"
        return urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))
    except ValueError:
        return url


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def looks_like_page(url: str) -> bool:
    path = urlsplit(url).path.lower()
    return not any(path.endswith(ext) for ext in NON_PAGE_EXTENSIONS)


@dataclass
class CrawlResult:
    pages_discovered: int = 1
    pages_scanned: int = 0
    links: list[dict] = field(default_factory=list)          # unique hyperlinks still to be checked
    images: list[dict] = field(default_factory=list)         # unique images still to be checked
    broken_anchors: list[dict] = field(default_factory=list)  # already-finished result rows
    anchors_checked: int = 0


async def crawl_site(start_url: str, max_depth: int, max_pages: int, fetch) -> CrawlResult:
    """Crawl from `start_url`. `fetch(url)` must return (html, final_url) or raise.

    Errors on the *start* page are raised to the caller (same behaviour as the single-page MVP);
    errors on any other page only skip that page.
    """
    try:
        html, final_url = await fetch(start_url)
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="The webpage took too long to respond.")
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"The webpage could not be fetched: {str(exc) or type(exc).__name__}")

    base_host = _host(final_url)
    seen = {normalize_url(start_url), normalize_url(final_url)}
    pages: dict[str, PageData] = {normalize_url(final_url): parse_page(html, final_url)}
    discovered = 1
    candidates: list[str] = []

    def queue_internal_pages(page: PageData) -> None:
        nonlocal discovered
        for link in page.links:
            url = link["url"]
            if link["link_type"] != "Internal" or not looks_like_page(url):
                continue
            key = normalize_url(url)
            if key not in seen:
                seen.add(key)
                discovered += 1
                candidates.append(url)

    queue_internal_pages(pages[normalize_url(final_url)])

    gate = asyncio.Semaphore(PAGE_CONCURRENCY)

    async def fetch_quietly(url: str):
        async with gate:
            try:
                return await fetch(url)
            except Exception:  # one unreadable page must not stop the crawl (it is still checked as a link)
                return None

    depth = 0
    while candidates and depth < max_depth and len(pages) < max_pages:
        depth += 1
        batch, candidates = candidates[: max_pages - len(pages)], []
        fetched = await asyncio.gather(*(fetch_quietly(url) for url in batch))
        for outcome in fetched:
            if outcome is None:
                continue
            page_html, page_final = outcome
            key = normalize_url(page_final)
            if _host(page_final) != base_host or key in pages:
                continue  # redirected off-site, or to a page we already scanned
            seen.add(key)
            pages[key] = parse_page(page_html, page_final)
            queue_internal_pages(pages[key])

    return _collect(pages, discovered)


def _collect(pages: dict[str, PageData], discovered: int) -> CrawlResult:
    result = CrawlResult(pages_discovered=discovered, pages_scanned=len(pages))
    links: dict[str, dict] = {}
    images: dict[str, dict] = {}
    for page in pages.values():
        for link in page.links:
            links.setdefault(link["url"], {**link, "resource_type": "Link", "source_page": page.url})
        for image in page.images:
            images.setdefault(image["url"], {**image, "resource_type": "Image", "source_page": page.url})
    result.links, result.images = list(links.values()), list(images.values())

    # Anchors can only be verified when the page they point at was scanned (we then know its ids).
    checked: set[str] = set()
    for page in pages.values():
        for target, fragment in page.anchor_refs:
            target_page = pages.get(normalize_url(target))
            full_url = f"{target}#{fragment}"
            if target_page is None or full_url in checked:
                continue
            checked.add(full_url)
            if not anchor_exists(fragment, target_page.ids):
                result.broken_anchors.append({
                    "url": full_url, "link_type": "Internal", "resource_type": "Anchor", "http_status": None,
                    "classification": "Broken", "final_url": target, "source_page": page.url,
                    "error_message": f"No element with id or name \"{fragment}\" exists on the target page.",
                    "redirect_chain": None, "redirect_loop": False})
    result.anchors_checked = len(checked)
    return result
