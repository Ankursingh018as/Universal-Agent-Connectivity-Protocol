"""
Website Interaction Service — A UACP node that can interact with websites.

Skills:
    fetch_page      — Fetch a webpage and return its text content
    extract_links   — Extract all links from a webpage
    extract_text    — Extract clean text from a webpage (strips HTML)
    search_web      — Search the web via DuckDuckGo Lite (no API key needed)
    fill_form       — Submit a form/POST data to a URL
    check_status    — Check if a website is up and return status code + headers

This service registers itself with the UACP registry so any UACP agent
can discover and use website interaction skills.

Usage:
    python web_service.py                       # port 8020, default registry
    python web_service.py --port 8020 --registry http://localhost:8000
"""
import asyncio
import re
import urllib.parse
from html.parser import HTMLParser
from typing import Any

import httpx
import uvicorn
from fastapi import FastAPI, Request

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

SERVICE_ID = "uacp://web-interact.service.local"
SERVICE_NAME = "web-interaction"
SERVICE_SKILLS = [
    "fetch_page",
    "extract_links",
    "extract_text",
    "search_web",
    "fill_form",
    "check_status",
]

DEFAULT_HEADERS = {
    "User-Agent": "UACP-WebService/1.0 (https://github.com/Ankursingh018as/Universal-Agent-Connectivity-Protocol)",
}

# ---------------------------------------------------------------------------
# HTML helpers
# ---------------------------------------------------------------------------

class _TextExtractor(HTMLParser):
    """Simple HTML → plain text extractor."""

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._skip = False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip:
            text = data.strip()
            if text:
                self._parts.append(text)

    def get_text(self) -> str:
        return "\n".join(self._parts)


class _LinkExtractor(HTMLParser):
    """Extract all <a href=...> links from HTML."""

    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.links: list[dict[str, str]] = []
        self._current_tag: str | None = None
        self._current_href: str | None = None
        self._texts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "a":
            self._current_tag = "a"
            href = dict(attrs).get("href", "")
            if href:
                self._current_href = urllib.parse.urljoin(self.base_url, href)
            self._texts = []

    def handle_data(self, data: str) -> None:
        if self._current_tag == "a":
            self._texts.append(data.strip())

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._current_href:
            self.links.append({
                "url": self._current_href,
                "text": " ".join(self._texts).strip(),
            })
            self._current_tag = None
            self._current_href = None


def _extract_text(html: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(html)
    return extractor.get_text()


def _extract_links(html: str, base_url: str) -> list[dict[str, str]]:
    extractor = _LinkExtractor(base_url)
    extractor.feed(html)
    return extractor.links


# ---------------------------------------------------------------------------
# Skill handlers
# ---------------------------------------------------------------------------

async def _fetch_page(input_data: dict[str, Any]) -> dict[str, Any]:
    """Fetch a webpage and return HTML + metadata."""
    url = input_data.get("url", "")
    if not url:
        return {"status": "error", "error": "Missing 'url' parameter"}

    async with httpx.AsyncClient(timeout=25.0, headers=DEFAULT_HEADERS, follow_redirects=True) as client:
        resp = await client.get(url)

    html = resp.text
    # Truncate very large pages
    max_len = int(input_data.get("max_length", 50000))
    truncated = len(html) > max_len
    if truncated:
        html = html[:max_len]

    return {
        "status": "success",
        "url": str(resp.url),
        "status_code": resp.status_code,
        "content_type": resp.headers.get("content-type", ""),
        "html": html,
        "truncated": truncated,
    }


async def _extract_text_skill(input_data: dict[str, Any]) -> dict[str, Any]:
    """Fetch a webpage and extract clean text content."""
    url = input_data.get("url", "")
    if not url:
        return {"status": "error", "error": "Missing 'url' parameter"}

    async with httpx.AsyncClient(timeout=25.0, headers=DEFAULT_HEADERS, follow_redirects=True) as client:
        resp = await client.get(url)

    text = _extract_text(resp.text)
    max_len = int(input_data.get("max_length", 10000))
    truncated = len(text) > max_len
    if truncated:
        text = text[:max_len]

    return {
        "status": "success",
        "url": str(resp.url),
        "text": text,
        "truncated": truncated,
    }


async def _extract_links_skill(input_data: dict[str, Any]) -> dict[str, Any]:
    """Fetch a webpage and extract all links."""
    url = input_data.get("url", "")
    if not url:
        return {"status": "error", "error": "Missing 'url' parameter"}

    async with httpx.AsyncClient(timeout=25.0, headers=DEFAULT_HEADERS, follow_redirects=True) as client:
        resp = await client.get(url)

    links = _extract_links(resp.text, str(resp.url))
    # Optional filter
    pattern = input_data.get("filter", "")
    if pattern:
        links = [l for l in links if re.search(pattern, l["url"], re.IGNORECASE)]

    limit = int(input_data.get("limit", 100))
    return {
        "status": "success",
        "url": str(resp.url),
        "total_links": len(links),
        "links": links[:limit],
    }


async def _search_web(input_data: dict[str, Any]) -> dict[str, Any]:
    """Search the web using DuckDuckGo Lite (no API key required)."""
    query = input_data.get("query", "")
    if not query:
        return {"status": "error", "error": "Missing 'query' parameter"}

    search_url = "https://lite.duckduckgo.com/lite/"
    async with httpx.AsyncClient(timeout=25.0, headers=DEFAULT_HEADERS, follow_redirects=True) as client:
        resp = await client.post(search_url, data={"q": query})

    # Parse results from DuckDuckGo Lite HTML
    links = _extract_links(resp.text, "https://lite.duckduckgo.com")
    results = []
    for link in links:
        url = link["url"]
        # Filter out DuckDuckGo internal links
        if "duckduckgo.com" in url or not url.startswith("http"):
            continue
        results.append({"title": link["text"] or url, "url": url})

    limit = int(input_data.get("limit", 10))
    return {
        "status": "success",
        "query": query,
        "results": results[:limit],
    }


async def _fill_form(input_data: dict[str, Any]) -> dict[str, Any]:
    """Submit form data (POST) to a URL."""
    url = input_data.get("url", "")
    if not url:
        return {"status": "error", "error": "Missing 'url' parameter"}

    form_data = input_data.get("data", {})
    content_type = input_data.get("content_type", "form")

    async with httpx.AsyncClient(timeout=25.0, headers=DEFAULT_HEADERS, follow_redirects=True) as client:
        if content_type == "json":
            resp = await client.post(url, json=form_data)
        else:
            resp = await client.post(url, data=form_data)

    try:
        body = resp.json()
    except Exception:
        body = resp.text[:5000]

    return {
        "status": "success" if resp.is_success else "error",
        "url": str(resp.url),
        "status_code": resp.status_code,
        "response": body,
    }


async def _check_status(input_data: dict[str, Any]) -> dict[str, Any]:
    """Check if a website is up and return status + headers."""
    url = input_data.get("url", "")
    if not url:
        return {"status": "error", "error": "Missing 'url' parameter"}

    try:
        async with httpx.AsyncClient(timeout=15.0, headers=DEFAULT_HEADERS, follow_redirects=True) as client:
            # Try GET instead of HEAD — some servers don't support HEAD well
            resp = await client.get(url)
        return {
            "status": "success",
            "url": str(resp.url),
            "is_up": True,
            "status_code": resp.status_code,
            "headers": dict(resp.headers),
        }
    except (httpx.HTTPError, httpx.TimeoutException) as e:
        return {
            "status": "error",
            "url": url,
            "is_up": False,
            "error": str(e),
        }


SKILL_HANDLERS = {
    "fetch_page": _fetch_page,
    "extract_links": _extract_links_skill,
    "extract_text": _extract_text_skill,
    "search_web": _search_web,
    "fill_form": _fill_form,
    "check_status": _check_status,
}

# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

def create_app(registry_url: str = "http://localhost:8000", port: int = 8020) -> FastAPI:
    app = FastAPI(title="UACP Web Interaction Service", version="1.0")

    @app.get("/.uacp/meta")
    async def meta():
        return {
            "id": SERVICE_ID,
            "name": SERVICE_NAME,
            "skills": SERVICE_SKILLS,
            "version": "1.0",
            "protocol": "UACP/1.0",
            "type": "web-interaction",
        }

    @app.post("/uacp/task")
    async def task(request: Request):
        body = await request.json()
        skill = body.get("task", "")
        input_data = body.get("input", {})

        handler = SKILL_HANDLERS.get(skill)
        if not handler:
            return {
                "status": "error",
                "error": f"Unknown skill '{skill}'. Available: {SERVICE_SKILLS}",
            }
        result = await handler(input_data)
        return {"status": result.get("status", "success"), "result": result}

    @app.get("/uacp/verify")
    async def verify():
        return {
            "id": SERVICE_ID,
            "status": "verified",
            "protocol": "UACP/1.0",
            "skills": SERVICE_SKILLS,
        }

    @app.on_event("startup")
    async def register():
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(
                    f"{registry_url}/uacp/register",
                    json={
                        "id": SERVICE_ID,
                        "endpoint": f"http://localhost:{port}",
                        "skills": SERVICE_SKILLS,
                    },
                )
                print(f"[Web Service] Registered with UACP registry ({len(SERVICE_SKILLS)} skills)")
        except Exception as e:
            print(f"[Web Service] Registry registration skipped: {e}")

    return app


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(description="UACP Website Interaction Service")
    parser.add_argument("--port", type=int, default=8020, help="Service port")
    parser.add_argument("--registry", default="http://localhost:8000", help="UACP registry URL")
    args = parser.parse_args()

    app = create_app(registry_url=args.registry, port=args.port)
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
