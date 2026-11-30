"""Image download / proxy with safeguards (size, type, basic SSRF)."""
from __future__ import annotations

import hashlib
import ipaddress
import re
import socket
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.config import MAX_DOWNLOAD_MB, USER_AGENT

BLOCKED_HOSTS = {"localhost", "metadata.google.internal", "169.254.169.254"}
EXT_BY_TYPE = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/svg+xml": ".svg",
    "image/avif": ".avif",
    "image/bmp": ".bmp",
}


def _is_blocked_url(url: str) -> str | None:
    try:
        p = urlparse(url)
    except Exception:
        return "invalid URL"
    if p.scheme not in ("http", "https"):
        return "only http/https are allowed"
    host = (p.hostname or "").lower()
    if not host or host in BLOCKED_HOSTS:
        return "blocked host"
    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return "private/blocked host (anti-SSRF)"
    except socket.gaierror:
        return "host not found"
    return None


async def fetch_image_bytes(url: str, max_mb: int | None = None) -> tuple[bytes, str, str]:
    """Returns (bytes, content_type, final_url). Raises ValueError / httpx.HTTPError.

    `max_mb` overrides MAX_DOWNLOAD_MB for a single request (used for vision payloads).
    """
    err = _is_blocked_url(url)
    if err:
        raise ValueError(err)
    limit_mb = MAX_DOWNLOAD_MB if max_mb is None else max_mb
    max_bytes = limit_mb * 1024 * 1024
    headers = {"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8"}
    async with httpx.AsyncClient(headers=headers, timeout=25.0, follow_redirects=True) as client:
        async with client.stream("GET", url) as r:
            r.raise_for_status()
            ctype = (r.headers.get("content-type", "") or "").split(";")[0].strip().lower()
            if ctype and not ctype.startswith("image/"):
                raise ValueError(f"not an image (content-type: {ctype})")
            total = 0
            buf = bytearray()
            async for chunk in r.aiter_bytes(65536):
                buf += chunk
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError(f"image > {limit_mb} MB, rejected")
            final_url = str(r.url)
            return bytes(buf), ctype or "image/jpeg", final_url


def save_image(content: bytes, query: str, content_type: str, dest_dir: Path = Path("downloads")) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    ext = EXT_BY_TYPE.get(content_type.lower(), ".jpg")
    slug = re.sub(r"[^a-z0-9]+", "-", query.strip().lower())[:40].strip("-") or "image"
    digest = hashlib.sha256(content).hexdigest()[:12]
    return dest_dir / f"{slug}-{digest}{ext}"
