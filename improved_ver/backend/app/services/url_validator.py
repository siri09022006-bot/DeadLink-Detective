import ipaddress
import socket
from urllib.parse import urlsplit

from fastapi import HTTPException


def validate_public_url(url: str) -> str:
    try:
        parts = urlsplit(url)
        if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
            raise ValueError("Only complete HTTP or HTTPS URLs are supported.")
        if parts.username or parts.password:
            raise ValueError("URLs containing credentials are not allowed.")
        host = parts.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
            raise ValueError("Local network destinations are not allowed.")
        try:
            addresses = [ipaddress.ip_address(host)]
        except ValueError:
            records = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80), type=socket.SOCK_STREAM)
            addresses = [ipaddress.ip_address(record[4][0]) for record in records]
        if not addresses or any(not address.is_global for address in addresses):
            raise ValueError("Private or reserved network destinations are not allowed.")
        return url
    except (ValueError, socket.gaierror, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc) or "The URL could not be resolved safely.") from exc
