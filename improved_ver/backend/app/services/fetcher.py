"""Fetches one HTML page safely (moved out of the route so the crawler can reuse it)."""
from urllib.parse import urljoin

import httpx
from fastapi import HTTPException

from .url_validator import validate_public_url

MAX_PAGE_BYTES = 2_000_000
MAX_PAGE_REDIRECTS = 6


async def fetch_page(url: str) -> tuple[str, str]:
    """Return (html, final_url). Every redirect hop is re-validated against the SSRF rules."""
    current = url
    timeout = httpx.Timeout(15.0, connect=6.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, trust_env=False,
                                 headers={"User-Agent": "DeadLinkDetective/1.0 (+local link audit)"}) as client:
        for _ in range(MAX_PAGE_REDIRECTS):
            validate_public_url(current)
            async with client.stream("GET", current) as response:
                if response.is_redirect and response.headers.get("location"):
                    current = urljoin(str(response.url), response.headers["location"])
                    continue
                if response.status_code < 200 or response.status_code >= 300:
                    raise HTTPException(status_code=422, detail=f"The webpage returned HTTP {response.status_code}.")
                content_type = response.headers.get("content-type", "")
                if content_type and "text/html" not in content_type and "application/xhtml+xml" not in content_type:
                    raise HTTPException(status_code=422, detail="The submitted URL did not return an HTML webpage.")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_PAGE_BYTES:
                        raise HTTPException(status_code=413, detail="The webpage is larger than the 2 MB scan limit.")
                encoding = response.encoding or "utf-8"
                return body.decode(encoding, errors="replace"), str(response.url)
    raise HTTPException(status_code=422, detail="The webpage redirected too many times.")
