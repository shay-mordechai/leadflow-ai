---
name: ssrf-safe-outbound-adapter
description: Enforce SSRF allowlists, redirect blocking, strict timeouts, and zero-secret error logging on outbound HTTP adapters. Use whenever adding or updating external API clients in src/modules/integrations/adapters/ or outbound fetch helpers.
---

1. **Strict Host Allowlist & Redirect Blocking:**
   - Validate every outbound URL against an explicit HTTPS scheme and domain allowlist (e.g., `graph.facebook.com`, approved CRM/PBX/payment hosts) before opening a socket.
   - Always pass `follow_redirects=False` on `httpx` clients so a `301`/`302` redirect cannot pivot to an internal host.
   - Block loopback, link-local, RFC1918 private ranges, and cloud metadata IPs (`169.254.169.254`) on resolved addresses.
2. **Explicit Timeouts & Bounded Payloads:**
   - Set explicit connect and read timeouts (`httpx.Timeout`) on every external request (keeping Gemini LLM HTTP calls at `7000ms`).
   - Bound response sizes and validate parsed JSON schemas with Pydantic before passing external data downstream.
3. **Zero-Secret & Zero-PII Error Handling:**
   - Never log raw `Authorization` headers, API keys, access tokens, or unmasked phone numbers/emails when an adapter raises `HTTPStatusError` or `RequestError`.
   - Scrub or hash PII (SHA-256 normalized identifiers for Meta CAPI) before outbound analytics/conversion dispatch.
4. **Required Tests:**
   - Test disallowed host rejection, HTTP redirect blocking (`follow_redirects=False`), timeout error handling, and absence of secrets/raw PII in logged exceptions.
