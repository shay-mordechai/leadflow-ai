import asyncio
import ipaddress
import logging
import socket
from urllib.parse import urlsplit

import httpx
from pydantic import SecretStr

from src.core.config import settings

logger = logging.getLogger("TavilyAdapter")

TAVILY_API_HOST = "api.tavily.com"
TAVILY_SEARCH_URL = "https://api.tavily.com/search"
TAVILY_EXTRACT_URL = "https://api.tavily.com/extract"
_MAX_RESULTS = 20
_MAX_DNS_LOOKUP_SECONDS = 2.0


def _api_key() -> str:
    configured_key = settings.TAVILY_API_KEY
    if isinstance(configured_key, SecretStr):
        return configured_key.get_secret_value().strip()
    return str(configured_key or "").strip()


def _is_tavily_endpoint(endpoint: str) -> bool:
    parsed = urlsplit(endpoint)
    return parsed.scheme == "https" and parsed.hostname == TAVILY_API_HOST


def _validated_website_url(url: str) -> str | None:
    if not isinstance(url, str):
        return None

    try:
        parsed = urlsplit(url.strip())
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return None

    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or (port is not None and port not in {80, 443})
        or hostname.lower() == "localhost"
        or hostname.lower().endswith((".localhost", ".local"))
    ):
        return None

    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        if not address.is_global:
            return None

    return parsed.geturl()


async def _has_only_public_addresses(url: str) -> bool:
    parsed = urlsplit(url)
    hostname = parsed.hostname
    if hostname is None:
        return False

    try:
        ipaddress.ip_address(hostname)
        return True
    except ValueError:
        pass

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        records = await asyncio.wait_for(
            asyncio.get_running_loop().getaddrinfo(hostname, port, type=socket.SOCK_STREAM),
            timeout=min(settings.TAVILY_TIMEOUT_SECONDS, _MAX_DNS_LOOKUP_SECONDS),
        )
    except (OSError, TimeoutError, ValueError):
        return False

    addresses = {record[4][0] for record in records}
    if not addresses:
        return False
    try:
        return all(ipaddress.ip_address(address).is_global for address in addresses)
    except ValueError:
        return False


async def _post(endpoint: str, payload: dict) -> dict | None:
    if not _is_tavily_endpoint(endpoint):
        logger.warning("Tavily request rejected because the API host is not allowlisted.")
        return None

    api_key = _api_key()
    if not api_key:
        logger.warning("Tavily request skipped because TAVILY_API_KEY is not configured.")
        return None

    payload["api_key"] = api_key
    try:
        async with httpx.AsyncClient(
            timeout=settings.TAVILY_TIMEOUT_SECONDS,
            follow_redirects=False,
        ) as client:
            response = await client.post(endpoint, json=payload)
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException:
        logger.warning("Tavily request timed out.")
        return None
    except (httpx.HTTPError, ValueError):
        logger.warning("Tavily request failed.")
        return None

    if not isinstance(data, dict):
        logger.warning("Tavily returned an invalid response.")
        return None
    return data


async def search_market_research(query: str, max_results: int = 5) -> list[dict[str, str]]:
    if not isinstance(query, str) or not query.strip():
        return []

    try:
        result_limit = max(1, min(int(max_results), _MAX_RESULTS))
    except (TypeError, ValueError):
        result_limit = 5

    data = await _post(
        TAVILY_SEARCH_URL,
        {
            "query": query.strip(),
            "search_depth": "basic",
            "include_answer": False,
            "max_results": result_limit,
        },
    )
    if data is None:
        return []

    results = data.get("results", [])
    if not isinstance(results, list):
        logger.warning("Tavily returned an invalid search-results collection.")
        return []

    normalized_results: list[dict[str, str]] = []
    for item in results:
        if not isinstance(item, dict):
            continue
        normalized_results.append(
            {
                key: value
                for key in ("title", "url", "content")
                if isinstance((value := item.get(key)), str)
            }
        )
    return normalized_results


async def extract_website_content(url: str) -> str:
    safe_url = _validated_website_url(url)
    if safe_url is None:
        logger.warning("Tavily website extraction rejected an invalid or unsafe URL.")
        return ""
    if not await _has_only_public_addresses(safe_url):
        logger.warning("Tavily website extraction rejected a non-public website host.")
        return ""

    data = await _post(TAVILY_EXTRACT_URL, {"urls": [safe_url]})
    if data is None:
        return ""

    results = data.get("results", [])
    if not isinstance(results, list):
        logger.warning("Tavily returned an invalid website-extraction collection.")
        return ""
    for item in results:
        if not isinstance(item, dict):
            continue
        content = item.get("raw_content") or item.get("content")
        if isinstance(content, str):
            return content
    return ""
