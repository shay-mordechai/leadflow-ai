# src/services/communication/whatsapp.py
import logging
import os
import tempfile
from typing import Any

import requests

from src.core.config import settings

logger = logging.getLogger("WhatsAppAdapter")

GRAPH_HOST = "https://graph.facebook.com"


def _digits_only(phone: str) -> str:
    return "".join(ch for ch in (phone or "") if ch.isdigit())


def build_interactive_buttons_payload(body: str, buttons: list[dict[str, str]]) -> dict[str, Any]:
    """Build a native WhatsApp quick-reply message payload."""
    body = (body or "").strip()
    if not body or not 1 <= len(buttons) <= 3:
        raise ValueError("Interactive button messages require body text and one to three buttons")

    replies = []
    seen_ids = set()
    for button in buttons:
        button_id = str(button.get("id") or "").strip()
        title = str(button.get("title") or "").strip()
        if not button_id or len(button_id) > 256 or not title or len(title) > 20:
            raise ValueError(
                "Interactive buttons require an ID and a title of at most 20 characters"
            )
        if button_id in seen_ids:
            raise ValueError("Interactive button IDs must be unique")
        seen_ids.add(button_id)
        replies.append({"type": "reply", "reply": {"id": button_id, "title": title}})

    return {
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body},
            "action": {"buttons": replies},
        },
    }


class WhatsAppAdapter:
    """
    Native Meta WhatsApp Cloud API adapter (Graph).
    Twilio is no longer used for outbound WhatsApp traffic.
    """

    def __init__(self):
        self.access_token = settings.META_ACCESS_TOKEN
        self.phone_number_id = settings.WHATSAPP_PHONE_ID
        self.api_version = getattr(settings, "GRAPH_API_VERSION", "v21.0") or "v21.0"

    def _is_production(self) -> bool:
        return (settings.APP_ENV or "").lower() == "production"

    def _credentials(
        self, access_token: str | None = None, phone_number_id: str | None = None
    ) -> tuple[str, str]:
        token = (access_token or self.access_token or "").strip()
        phone_id = (phone_number_id or self.phone_number_id or "").strip()
        return token, phone_id

    def is_configured(
        self, access_token: str | None = None, phone_number_id: str | None = None
    ) -> bool:
        token, phone_id = self._credentials(access_token, phone_number_id)
        return bool(token and phone_id)

    def send_template_message(
        self,
        to_phone: str,
        template_name: str,
        language_code: str = "he",
        body_params: list[str] | None = None,
        phone_number_id: str | None = None,
        access_token: str | None = None,
        template_components: list[dict[str, Any]] | None = None,
    ) -> bool:
        """
        Sends an approved Meta WhatsApp template message via Cloud API (Graph API v21.0).
        """
        token, phone_id = self._credentials(access_token, phone_number_id)
        clean_phone = _digits_only(to_phone)
        template_name = (template_name or "").strip()

        if not clean_phone or not template_name:
            logger.warning("Refusing template send: missing destination phone or template name.")
            return False

        if not token or not phone_id:
            if self._is_production():
                logger.error(
                    "Graph API credentials missing in production; template message not sent."
                )
                return False
            logger.warning(
                "[DEV MOCK] Meta credentials missing. Would send template '%s' with %d body parameters.",
                template_name,
                len(body_params or []),
            )
            return True

        url = f"{GRAPH_HOST}/{self.api_version}/{phone_id}/messages"
        components = []
        if body_params:
            parameters_list = [{"type": "text", "text": str(p)} for p in body_params]
            components.append(
                {
                    "type": "body",
                    "parameters": parameters_list,
                }
            )
        components.extend(template_components or [])

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language_code},
                "components": components,
            },
        }
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        try:
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            if response.status_code >= 400:
                logger.error(
                    "Graph API template send failed (status=%s); response body redacted.",
                    response.status_code,
                )
                return False
            data = response.json() if response.content else {}
            message_id = (data.get("messages") or [{}])[0].get("id")
            logger.info(
                "Graph WhatsApp template message sent (template=%s, id=%s)",
                template_name,
                message_id,
            )
            return True
        except requests.exceptions.RequestException as exc:
            logger.error("Network error sending Graph WhatsApp template message: %s", exc)
            return False
        except Exception as exc:
            logger.error("Unexpected Graph template send error: %s", exc)
            return False

    def send_interactive_buttons(
        self,
        to_phone: str,
        body: str,
        buttons: list[dict[str, str]],
        *,
        service_window_open: bool,
        template_name: str | None = None,
        language_code: str = "he",
        body_params: list[str] | None = None,
        phone_number_id: str | None = None,
        access_token: str | None = None,
    ) -> bool:
        """Send native quick replies in-window, or an approved template otherwise."""
        try:
            interactive_payload = build_interactive_buttons_payload(body, buttons)
        except (AttributeError, TypeError, ValueError) as exc:
            logger.warning("Refusing invalid interactive button message: %s", exc)
            return False

        if not service_window_open:
            template_components = [
                {
                    "type": "button",
                    "sub_type": "quick_reply",
                    "index": str(index),
                    "parameters": [{"type": "payload", "payload": button["id"]}],
                }
                for index, button in enumerate(buttons)
            ]
            return self.send_template_message(
                to_phone=to_phone,
                template_name=template_name or "",
                language_code=language_code,
                body_params=body_params,
                phone_number_id=phone_number_id,
                access_token=access_token,
                template_components=template_components,
            )

        return self._send_message_payload(
            to_phone,
            interactive_payload,
            phone_number_id=phone_number_id,
            access_token=access_token,
            message_kind="interactive button",
        )

    def send_interactive_list(
        self,
        to_phone: str,
        body: str,
        button_title: str,
        sections: list[dict[str, Any]],
        *,
        service_window_open: bool,
        template_name: str | None = None,
        language_code: str = "he",
        body_params: list[str] | None = None,
        phone_number_id: str | None = None,
        access_token: str | None = None,
    ) -> bool:
        """Send a native list menu in-window, or an approved template otherwise."""
        body = (body or "").strip()
        button_title = (button_title or "").strip()
        row_count = sum(len(section.get("rows", [])) for section in sections)
        if not body or not button_title or len(button_title) > 20 or not sections or row_count > 10:
            logger.warning("Refusing invalid interactive list message.")
            return False

        for section in sections:
            if not section.get("title") or len(section["title"]) > 24 or not section.get("rows"):
                logger.warning("Refusing interactive list with an invalid section.")
                return False
            for row in section["rows"]:
                if (
                    not row.get("id")
                    or not row.get("title")
                    or len(row["title"]) > 24
                    or len(row.get("description", "")) > 72
                ):
                    logger.warning("Refusing interactive list with an invalid row.")
                    return False

        if not service_window_open:
            return self.send_template_message(
                to_phone=to_phone,
                template_name=template_name or "",
                language_code=language_code,
                body_params=body_params,
                phone_number_id=phone_number_id,
                access_token=access_token,
            )

        payload = {
            "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": body},
                "action": {
                    "button": button_title,
                    "sections": sections,
                },
            },
        }
        return self._send_message_payload(
            to_phone,
            payload,
            phone_number_id=phone_number_id,
            access_token=access_token,
            message_kind="interactive list",
        )

    def send_whatsapp_flow(
        self,
        to_phone: str,
        body: str,
        flow_id: str,
        flow_token: str,
        *,
        flow_cta: str = "Continue",
        first_screen: str = "WELCOME",
        flow_action_data: dict[str, Any] | None = None,
        service_window_open: bool,
        template_name: str | None = None,
        language_code: str = "he",
        body_params: list[str] | None = None,
        phone_number_id: str | None = None,
        access_token: str | None = None,
    ) -> bool:
        """Launch a WhatsApp Flow in-window or through its approved Flow template."""
        body = (body or "").strip()
        flow_id = (flow_id or "").strip()
        flow_token = (flow_token or "").strip()
        flow_cta = (flow_cta or "").strip()
        first_screen = (first_screen or "").strip()
        if (
            not body
            or not flow_id
            or not flow_token
            or not flow_cta
            or len(flow_cta) > 20
            or not first_screen
        ):
            logger.warning("Refusing invalid WhatsApp Flow message.")
            return False

        if not service_window_open:
            return self.send_template_message(
                to_phone=to_phone,
                template_name=template_name or "",
                language_code=language_code,
                body_params=body_params,
                phone_number_id=phone_number_id,
                access_token=access_token,
                template_components=[
                    {
                        "type": "button",
                        "sub_type": "flow",
                        "index": "0",
                        "parameters": [
                            {
                                "type": "action",
                                "action": {
                                    "flow_token": flow_token,
                                    "flow_action_data": flow_action_data or {},
                                },
                            }
                        ],
                    }
                ],
            )

        payload = {
            "type": "interactive",
            "interactive": {
                "type": "flow",
                "body": {"text": body},
                "action": {
                    "name": "flow",
                    "parameters": {
                        "flow_message_version": "3",
                        "flow_id": flow_id,
                        "flow_token": flow_token,
                        "flow_cta": flow_cta,
                        "flow_action": "navigate",
                        "flow_action_payload": {
                            "screen": first_screen,
                            "data": flow_action_data or {},
                        },
                    },
                },
            },
        }
        return self._send_message_payload(
            to_phone,
            payload,
            phone_number_id=phone_number_id,
            access_token=access_token,
            message_kind="WhatsApp Flow",
        )

    def _send_message_payload(
        self,
        to_phone: str,
        message_payload: dict[str, Any],
        *,
        phone_number_id: str | None,
        access_token: str | None,
        message_kind: str,
    ) -> bool:
        token, phone_id = self._credentials(access_token, phone_number_id)
        clean_phone = _digits_only(to_phone)
        if not clean_phone:
            logger.warning("Refusing %s send: missing destination phone.", message_kind)
            return False
        if not token or not phone_id:
            if self._is_production():
                logger.error(
                    "Graph API credentials missing in production; %s not sent.", message_kind
                )
                return False
            logger.warning("[DEV MOCK] Meta credentials missing. Would send %s.", message_kind)
            return True

        url = f"{GRAPH_HOST}/{self.api_version}/{phone_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            **message_payload,
        }
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            if response.status_code >= 400:
                logger.error(
                    "Graph API %s send failed (status=%s); response body redacted.",
                    message_kind,
                    response.status_code,
                )
                return False
            data = response.json() if response.content else {}
            message_id = (data.get("messages") or [{}])[0].get("id")
            logger.info("Graph WhatsApp %s sent (id=%s)", message_kind, message_id)
            return True
        except requests.exceptions.RequestException as exc:
            logger.error("Network error sending Graph WhatsApp %s: %s", message_kind, exc)
            return False
        except Exception as exc:
            logger.error("Unexpected Graph WhatsApp %s send error: %s", message_kind, exc)
            return False

    def send_proactive_lead_welcome(
        self,
        to_phone: str,
        lead_name: str,
        business_name: str,
        phone_number_id: str | None = None,
        access_token: str | None = None,
    ) -> bool:
        """
        Sends a proactive welcome greeting to a new lead.
        Attempts to use the configured WhatsApp template first (WHATSAPP_WELCOME_TEMPLATE),
        and does not fall back to a free-form text message outside an approved service window.
        """
        template_name = getattr(settings, "WHATSAPP_WELCOME_TEMPLATE", "lead_welcome_he")
        template_name = (template_name or "lead_welcome_he").strip()
        lead_name = lead_name or "יקר/ה"
        business_name = business_name or "העסק שלנו"

        success = self.send_template_message(
            to_phone=to_phone,
            template_name=template_name,
            language_code="he",
            body_params=[lead_name, business_name],
            phone_number_id=phone_number_id,
            access_token=access_token,
        )
        if not success:
            logger.warning(
                "Proactive WhatsApp welcome was not sent because template '%s' delivery failed.",
                template_name,
            )
        return success

    def send_message(
        self,
        to_phone: str,
        text: str,
        phone_number_id: str | None = None,
        access_token: str | None = None,
    ) -> bool:
        """
        Sends a WhatsApp text message via Meta Graph API.
        Mock replies are allowed only outside production when credentials are absent.
        """
        token, phone_id = self._credentials(access_token, phone_number_id)
        clean_phone = _digits_only(to_phone)
        body = (text or "").strip()

        if not clean_phone or not body:
            logger.warning("Refusing Graph send: missing destination or empty body.")
            return False

        if not token or not phone_id:
            if self._is_production():
                logger.error("Graph API credentials missing in production; message not sent.")
                return False
            logger.warning(
                "[DEV MOCK] Meta credentials missing. Would send a WhatsApp text message."
            )
            return True

        url = f"{GRAPH_HOST}/{self.api_version}/{phone_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            "type": "text",
            "text": {"preview_url": False, "body": body},
        }
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        try:
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            if response.status_code >= 400:
                logger.error(
                    "Graph API send failed (status=%s); response body redacted.",
                    response.status_code,
                )
                return False
            data = response.json() if response.content else {}
            message_id = (data.get("messages") or [{}])[0].get("id")
            logger.info("Graph WhatsApp text message sent (id=%s)", message_id)
            return True
        except requests.exceptions.RequestException as exc:
            logger.error("Network error sending Graph WhatsApp message: %s", exc)
            return False
        except Exception as exc:
            logger.error("Unexpected Graph send error: %s", exc)
            return False

    def download_media(
        self,
        media_id: str,
        access_token: str | None = None,
    ) -> str | None:
        """
        Downloads Cloud API media by Graph media id into a secure temp file.
        """
        token, _ = self._credentials(access_token, None)
        media_id = (media_id or "").strip()
        if not media_id:
            return None

        if not token:
            if self._is_production():
                logger.error("Cannot download Meta media in production without META_ACCESS_TOKEN.")
            else:
                logger.warning("[DEV MOCK] Cannot download Meta media without credentials.")
            return None

        headers = {"Authorization": f"Bearer {token}"}
        try:
            meta_url = f"{GRAPH_HOST}/{self.api_version}/{media_id}"
            meta_response = requests.get(meta_url, headers=headers, timeout=30)
            meta_response.raise_for_status()
            media_url = (meta_response.json() or {}).get("url")
            if not media_url:
                logger.error("Graph media lookup returned no URL for id %s", media_id)
                return None

            binary_response = requests.get(media_url, headers=headers, timeout=60)
            binary_response.raise_for_status()

            fd, save_path = tempfile.mkstemp(suffix=".ogg", prefix="wa_media_")
            with os.fdopen(fd, "wb") as handle:
                handle.write(binary_response.content)

            logger.info("Meta media downloaded to %s", save_path)
            return save_path
        except requests.exceptions.RequestException as exc:
            logger.error("Network error downloading Meta media %s: %s", media_id, exc)
            return None
        except Exception as exc:
            logger.error("Unexpected Meta media download error: %s", exc)
            return None


whatsapp_adapter = WhatsAppAdapter()
