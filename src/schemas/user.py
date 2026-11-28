# src/schemas/user.py
import re
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

NAME_REGEX = r"^[a-zA-Zא-ת\s\-\'\"\.]+$"
PHONE_REGEX = r"^(\+972|05)[0-9\-]{8,15}$"
SAFE_TEXT_REGEX = r"^[a-zA-Zא-ת0-9\s\-\.\'\"]+$"


class UserBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=50, description="User full name")
    business_name: str | None = Field(None, max_length=100)
    business_type: str = Field(..., max_length=50)
    other_business_type: str | None = Field(None, max_length=50)
    city_coverage: str | None = Field(None, max_length=50)
    personal_whatsapp: str | None = Field(None, max_length=20)
    business_whatsapp: str | None = Field(None, max_length=20)
    needs_new_number: bool = False

    @field_validator("full_name", "city_coverage", "business_name")
    @classmethod
    def validate_safe_text(cls, v: str | None):
        if v and not re.match(NAME_REGEX, v):
            raise ValueError("Field contains invalid characters.")
        return v

    @field_validator("personal_whatsapp", "business_whatsapp")
    @classmethod
    def validate_phones(cls, v: str | None):
        if v:
            clean_v = v.replace("-", "").replace(" ", "")
            if not re.match(r"^\+?[0-9]{9,15}$", clean_v):
                raise ValueError("Invalid phone number format.")
            return clean_v
        return v

    @field_validator("other_business_type")
    @classmethod
    def validate_strict_text(cls, v: str | None):
        if v:
            if not re.match(SAFE_TEXT_REGEX, v):
                raise ValueError("Field contains invalid characters.")
            v = re.sub(r"[<>]", "", v)
        return v


class UserCreate(UserBase):
    password: str = Field(..., min_length=12, description="Strong password required")

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v):
        if len(v) < 12:
            raise ValueError("Password must be at least 12 characters long")
        if not re.search(r"[A-Z]", v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not re.search(r"[a-z]", v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not re.search(r"\d", v):
            raise ValueError("Password must contain at least one digit")
        return v

    @model_validator(mode="after")
    def check_other_business_type(self):
        if self.business_type == "Other" and not self.other_business_type:
            raise ValueError("Please specify your business type in the text field.")
        return self


class VerifyOTP(BaseModel):
    email: EmailStr
    otp_code: str = Field(..., min_length=6, max_length=6)


class UserResponse(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str = Field(..., alias="name")
    name: str | None = None
    business_name: str | None = None
    business_type: str | None = None

    # FIX: Removed the alias that was confusing the frontend.
    # Now it perfectly syncs your PRO status!
    plan_tier: str = Field(default="STARTER")

    profile_image_url: str | None = None
    assigned_phone: str | None = None
    webhook_api_key: str | None = None
    meta_page_id: str | None = None
    instagram_account_id: str | None = None
    is_active: bool

    @model_validator(mode="after")
    def sync_name_fields(self):
        if not self.name:
            self.name = self.full_name
        return self

    # FIX: Added use_enum_values to ensure PlanTier.PRO is sent as "PRO"
    model_config = ConfigDict(from_attributes=True, populate_by_name=True, use_enum_values=True)


class AIAgentSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system_prompt: str | None = None
    voice_id: str = "default_voice_1"
    language: str = "he-IL"
    is_active: bool = True


class AISettingsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    business_name: str = Field(..., description="שם העסק")
    business_type: str = Field(..., description="תחום העיסוק")
    ai_tone: str = Field(default="Professional", description="סגנון דיבור (רשמי/חברי/מכירתי)")
    products_services: str | None = Field(None, description="ידע עסקי: שירותים ומחירים")
    custom_instructions: str | None = Field(None, description="הנחיות אישיות לבוט")
    summary_template: str | None = Field(None, description="תבנית סיכום פגישות מותאמת אישית")
    ai_agent: AIAgentSchema | None = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    otp_code: str = Field(..., min_length=6, max_length=6)
    new_password: str = Field(..., min_length=12, description="New strong password required")

    @field_validator("new_password")
    @classmethod
    def validate_password_strength(cls, v):
        if len(v) < 12:
            raise ValueError("Password must be at least 12 characters long")
        if not re.search(r"[A-Z]", v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not re.search(r"[a-z]", v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not re.search(r"\d", v):
            raise ValueError("Password must contain at least one digit")
        return v
