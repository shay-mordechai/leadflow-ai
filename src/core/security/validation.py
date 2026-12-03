# src/security/validation.py
import re
import uuid
from datetime import datetime, timedelta

import bleach
import jwt  # New import

from src.core.config import settings


# --- JWT TOKEN GENERATION ---
def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """
    Generates a JWT Token signed with the server's SECRET_KEY.
    Used for user authentication after OTP verification.
    """
    to_encode = data.copy()
    to_encode.setdefault("jti", str(uuid.uuid4()))
    to_encode.setdefault("token_version", 0)

    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        # Default expiration set in config (usually 24 hours)
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    # Standard JWT claims
    to_encode.update({"exp": expire})

    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm="HS256")

    return encoded_jwt


# --- INPUT SANITIZATION ---
class SecurityValidator:
    """
    OWASP Input Validation & Sanitization Utility.
    """

    # Strict Regex for Israeli Mobile Numbers (05X-XXXXXXX or +972-5X-XXXXXXX)
    # Prevents Injection via phone fields and ensures data integrity.
    ISRAEL_PHONE_REGEX = re.compile(r"^(?:\+972|0)(5[0-248-9])\-?\d{7}$")

    @staticmethod
    def sanitize_text(text: str | None) -> str:
        """
        Sanitizes input strings to prevent Stored Cross-Site Scripting (XSS).
        Removes all HTML tags and dangerous attributes.
        """
        if not text:
            return ""

        # 'strip=True' removes the tags entirely (e.g. <script>alert(1)</script> -> alert(1))
        # This renders the payload inert in an HTML context.
        cleaned = bleach.clean(text, tags=[], attributes={}, strip=True)
        return cleaned.strip()

    @staticmethod
    def validate_israeli_phone(phone: str) -> tuple[bool, str]:
        """
        Validates and normalizes phone numbers.
        Returns: (is_valid, normalized_number)
        """
        if not phone:
            return False, ""

        clean_num = re.sub(r"[\s\-]", "", phone)
        if clean_num.startswith("+972"):
            clean_num = "0" + clean_num[4:]

        match = SecurityValidator.ISRAEL_PHONE_REGEX.match(clean_num)
        if match:
            return True, clean_num
        return False, ""


def normalize_e164(phone: str | None, default_country_code: str = "972") -> str:
    """Normalize a phone number to canonical E.164 format."""
    if not phone:
        return ""

    raw = phone.strip()
    if raw.startswith("00"):
        raw = "+" + raw[2:]

    digits = "".join(character for character in raw if character.isdigit())
    if not digits:
        return ""

    if raw.startswith("+") or digits.startswith(default_country_code):
        normalized = "+" + digits
    else:
        local_digits = digits.removeprefix("0")
        normalized = "+" + default_country_code + local_digits

    if len(normalized) > 16:
        return ""
    if not normalized[1:].isdigit() or normalized[1] == "0":
        return ""
    return normalized
