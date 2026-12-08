import asyncio
from urllib.parse import urldefrag, urljoin

import httpx
from fastapi import HTTPException

from .url_validator import validate_public_url

CONCURRENCY = 10
TIMEOUT = httpx.Timeout(12.0, connect=6.0)
MAX_BODY = 256_000
REDIRECTS = {301, 302, 303, 307, 308}
MAX_REDIRECTS = 10  # a browser gives up at roughly 20; 10 is plenty for a link audit
FAILING = {"Broken", "Inaccessible"}  # what the report and the comparison call "broken"


def classify_status(status: int, redirected: bool = False) -> str:
    if status in {403, 429}:
        return "Unknown"
    if 200 <= status < 300:
        return "Redirected" if redirected else "Working"
    if 400 <= status < 600:
        return "Broken"
    return "Unknown"


async def _request(client: httpx.AsyncClient, url: str) -> httpx.Response:
    """HEAD first; fall back to a small ranged GET when the server refuses or mishandles HEAD."""
    response = await client.head(url, follow_redirects=False)
    if response.status_code in {403, 405, 429, 501}:
        async with client.stream("GET", url, follow_redirects=False, headers={"Range": f"bytes=0-{MAX_BODY - 1}"}) as get_response:
            received = 0
            async for chunk in get_response.aiter_bytes():
                received += len(chunk)
                if received >= MAX_BODY:
                    break
            return get_response
    return response


def _result(url, link_type, resource_type, status, classification, final_url, message, chain, loop=False) -> dict:
    return {"url": url, "link_type": link_type, "resource_type": resource_type, "http_status": status,
            "classification": classification, "final_url": final_url, "error_message": message,
            # A chain with a single hop means "no redirect", so it is not stored.
            "redirect_chain": chain if len(chain) > 1 else None, "redirect_loop": loop}


async def check_one(client: httpx.AsyncClient, url: str, link_type: str, semaphore: asyncio.Semaphore,
                    resource_type: str = "Link") -> dict:
    """Follow `url` hop by hop (max MAX_REDIRECTS), recording every hop and detecting loops."""
    async with semaphore:
        current = url
        chain: list[dict] = []          # [{"url": ..., "status": ...}] in the order they were requested
        seen = {urldefrag(url)[0]}      # URLs already visited, used for loop detection
        try:
            for _ in range(MAX_REDIRECTS + 1):
                validate_public_url(current)  # SSRF check on the original URL and on every redirect target
                response = await _request(client, current)
                status = response.status_code
                chain.append({"url": current, "status": status})
                location = response.headers.get("location")
                if status in REDIRECTS and location:
                    next_url = urljoin(current, location)
                    if urldefrag(next_url)[0] in seen:
                        chain.append({"url": next_url, "status": None})
                        path = " -> ".join(hop["url"] for hop in chain)
                        return _result(url, link_type, resource_type, status, "Broken", next_url,
                                       f"Redirect loop detected: {path}", chain, loop=True)
                    seen.add(urldefrag(next_url)[0])
                    current = next_url
                    continue
                classification = classify_status(status, redirected=len(chain) > 1)
                message = None
                content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if (resource_type == "Image" and classification in {"Working", "Redirected"} and content_type
                        and not content_type.startswith("image/") and content_type != "application/octet-stream"):
                    classification, message = "Broken", f"The URL responded but is not an image (content-type {content_type})."
                return _result(url, link_type, resource_type, status, classification, current, message, chain)
            return _result(url, link_type, resource_type, None, "Unknown", current,
                           f"Too many redirects (more than {MAX_REDIRECTS}).", chain)
        except httpx.TimeoutException:
            classification, message = "Inaccessible", "Request timed out."
        except HTTPException as exc:  # blocked by the SSRF validator (private address, bad scheme, ...)
            classification, message = "Inaccessible", str(exc.detail)[:500]
        except Exception as exc:  # one bad link must never abort the whole scan
            classification, message = "Inaccessible", (str(exc) or type(exc).__name__)[:500]
        return _result(url, link_type, resource_type, None, classification, current, message, chain)


async def check_links(items: list[dict]) -> list[dict]:
    """Check links and images concurrently. Results come back in the same order as `items`."""
    semaphore = asyncio.Semaphore(CONCURRENCY)
    limits = httpx.Limits(max_connections=CONCURRENCY, max_keepalive_connections=CONCURRENCY)
    async with httpx.AsyncClient(timeout=TIMEOUT, limits=limits, follow_redirects=False, trust_env=False,
                                 headers={"User-Agent": "DeadLinkDetective/1.0 (+local link audit)"}) as client:
        results = await asyncio.gather(*(
            check_one(client, item["url"], item["link_type"], semaphore, item.get("resource_type", "Link"))
            for item in items))
    return [{**result, "source_page": item.get("source_page")} for item, result in zip(items, results)]
