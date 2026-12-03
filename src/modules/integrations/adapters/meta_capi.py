import asyncio
import hashlib
import ipaddress
import logging
import socket
import time

import httpx

from src.core.security.validation import normalize_e164

logger = logging.getLogger("MetaCAPI")

GRAPH_API_VERSION = "v21.0"
GRAPH_API_HOST = "graph.facebook.com"
DNS_LOOKUP_TIMEOUT_SECONDS = 2.0
ALLOWED_EVENTS = {"Lead", "Schedule", "Purchase"}


def _sha256_normalized(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


async def _has_only_public_graph_addresses() -> bool:
    try:
        records = await asyncio.wait_for(
            asyncio.get_running_loop().getaddrinfo(
                GRAPH_API_HOST,
                443,
                type=socket.SOCK_STREAM,
            ),
            timeout=DNS_LOOKUP_TIMEOUT_SECONDS,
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


class MetaCAPIAdapter:
    async def send_event(
        self,
        *,
        pixel_id: str,
        access_token: str,
        event_name: str,
        event_id: str,
        phone_number: str | None = None,
        email: str | None = None,
        ctwa_clid: str | None = None,
        external_id: str | None = None,
        value: float | None = None,
        currency: str | None = None,
    ) -> dict:
        if not pixel_id.isdecimal():
            raise ValueError("Meta Pixel/Dataset ID must be numeric")
        if not access_token.strip():
            raise ValueError("Meta CAPI access token is required")
        if event_name not in ALLOWED_EVENTS:
            raise ValueError("Unsupported Meta CAPI event")
        if not event_id.strip():
            raise ValueError("Meta CAPI event ID is required")
        if not await _has_only_public_graph_addresses():
            raise RuntimeError("Meta Graph API hostname did not resolve exclusively to public IPs")

        user_data: dict[str, list[str] | str] = {}
        normalized_phone = normalize_e164(phone_number)
        if normalized_phone:
            phone_digits = "".join(
                character for character in normalized_phone if character.isdigit()
            )
            user_data["ph"] = [_sha256_normalized(phone_digits)]

        normalized_email = (email or "").strip().lower()
        if normalized_email and "@" in normalized_email:
            user_data["em"] = [_sha256_normalized(normalized_email)]

        if external_id and external_id.strip():
            user_data["external_id"] = [_sha256_normalized(external_id.strip())]

        if ctwa_clid and ctwa_clid.strip():
            user_data["ctwa_clid"] = ctwa_clid.strip()

        event: dict = {
            "event_name": event_name,
            "event_time": int(time.time()),
            "event_id": event_id,
            "action_source": "business_messaging",
            "user_data": user_data,
        }
        if value is not None:
            event["custom_data"] = {"value": value, "currency": currency or "USD"}

        url = f"https://{GRAPH_API_HOST}/{GRAPH_API_VERSION}/{pixel_id}/events"
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
            response = await client.post(
                url,
                params={"access_token": access_token},
                json={"data": [event]},
            )
            response.raise_for_status()
            payload = response.json()

        if not isinstance(payload, dict):
            raise TypeError("Meta CAPI returned an invalid response")
        return payload


meta_capi_adapter = MetaCAPIAdapter()
