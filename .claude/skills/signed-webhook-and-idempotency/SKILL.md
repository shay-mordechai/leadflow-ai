---
name: signed-webhook-and-idempotency
description: Enforce fail-closed cryptographic signature verification, E.164 normalization, and Redis/DB idempotency on inbound webhooks and payment callbacks. Use whenever creating or modifying webhook endpoints in src/modules/integrations/webhooks/ or billing callbacks.
---

1. **Fail-Closed Signature Verification (`401`/`403`):**
   - Validate cryptographic signatures before parsing business payloads or touching the database (`X-Hub-Signature-256` with replay-window checks for Meta; constant-time `hmac.compare_digest` on `X-Twilio-Signature` for telephony; `X-Tenant-Key` / HMAC-SHA256 for campaign and payment webhooks).
   - Reject missing, malformed, or invalid signatures immediately with HTTP `401` or `403`—never fail open when a secret is unset.
2. **E.164 Normalization & Atomic Idempotency (`SET NX`):**
   - Normalize phone numbers to strict E.164 (`+972...`) before checking or reserving idempotency keys so different formatting of the same number cannot bypass deduplication.
   - Deduplicate inbound events by provider event/message/call ID (`message_id`, `CallSid`, `transaction_id`) using Redis `SET NX` with an explicit TTL (and DB `UNIQUE` constraints for financial/billing events).
3. **Fast Acknowledgement & Queue Offloading:**
   - Enqueue heavy LLM, audio, or CRM work onto the dedicated Celery queue (`realtime_chat`, `audio_queue`, `mutations`) and return HTTP `200`/`202` quickly so upstream providers do not trigger retry storms (סופות של ניסיונות חוזרים).
4. **Required Tests:**
   - Add tests verifying: (a) invalid/missing signature rejection (`401`/`403`), (b) duplicate event suppression without duplicate DB rows or tasks, and (c) PII redaction (`mask_phone`, `mask_body`) in webhook logs.
