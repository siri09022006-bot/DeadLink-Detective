import asyncio

import httpx

from .url_validator import validate_public_url

CONCURRENCY = 10
TIMEOUT = httpx.Timeout(12.0, connect=6.0)
MAX_BODY = 256_000
REDIRECTS = {301, 302, 303, 307, 308}


def classify_status(status: int, redirected: bool = False) -> str:
    if status in {403, 429}:
        return "Unknown"
    if 200 <= status < 300:
        return "Redirected" if redirected else "Working"
    if 400 <= status < 600:
        return "Broken"
    return "Unknown"


async def check_one(client: httpx.AsyncClient, url: str, link_type: str, semaphore: asyncio.Semaphore) -> dict:
    async with semaphore:
        current = url
        redirected = False
        try:
            for _ in range(6):
                validate_public_url(current)
                response = await client.head(current, follow_redirects=False)
                if response.status_code in {405, 501} or response.status_code in {403, 429}:
                    async with client.stream("GET", current, follow_redirects=False, headers={"Range": f"bytes=0-{MAX_BODY - 1}"}) as get_response:
                        received = 0
                        async for chunk in get_response.aiter_bytes():
                            received += len(chunk)
                            if received >= MAX_BODY:
                                break
                        response = get_response
                if response.status_code in REDIRECTS and response.headers.get("location"):
                    redirected = True
                    current = str(response.url.join(response.headers["location"]))
                    continue
                status = response.status_code
                classification = classify_status(status, redirected)
                return {"url": url, "link_type": link_type, "http_status": status, "classification": classification,
                        "final_url": str(response.url), "error_message": None}
            return {"url": url, "link_type": link_type, "http_status": None, "classification": "Unknown",
                    "final_url": current, "error_message": "Too many redirects."}
        except httpx.TimeoutException:
            classification, message, status = "Inaccessible", "Request timed out.", None
        except httpx.RequestError as exc:
            classification, message, status = "Inaccessible", str(exc)[:500], None
        except Exception as exc:
            classification, message, status = "Inaccessible", str(exc)[:500], None
        return {"url": url, "link_type": link_type, "http_status": status, "classification": classification,
                "final_url": current, "error_message": message}


async def check_links(links: list[dict[str, str]]) -> list[dict]:
    semaphore = asyncio.Semaphore(CONCURRENCY)
    limits = httpx.Limits(max_connections=CONCURRENCY, max_keepalive_connections=CONCURRENCY)
    async with httpx.AsyncClient(timeout=TIMEOUT, limits=limits, follow_redirects=False, trust_env=False,
                                 headers={"User-Agent": "DeadLinkDetective/1.0 (+local link audit)"}) as client:
        return await asyncio.gather(*(check_one(client, item["url"], item["link_type"], semaphore) for item in links))
