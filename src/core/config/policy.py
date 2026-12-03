from typing import Any

YOGA_STUDIO_POLICY_HEBREW = """
מדיניות הביטולים וההרשמה של My-LeadsAI:
1. ביטול מעל 24 שעות: ללא עלות.
2. ביטול מתחת ל-24 שעות: רשימת המתנה. אם נתפס - אין חיוב. לא נתפס - יש חיוב.
3. רשימת המתנה: כל הקודמת זוכה.
"""

PLAN_ENTITLEMENTS: dict[str, dict[str, Any]] = {
    "BASIC": {
        "fast_response": True,
        "rag": True,
        "max_pre_call_briefs_per_month": 3,
        "max_call_analyses_per_month": 2,
        "lead_warming_enabled": False,
        "marketing_advisor_mode": "teaser",
        "max_marketing_advisor_tastes": 1,
    },
    "PREMIUM": {
        "fast_response": True,
        "rag": True,
        "max_pre_call_briefs_per_month": None,
        "max_call_analyses_per_month": None,
        "lead_warming_enabled": True,
        "marketing_advisor_mode": "full",
        "max_marketing_advisor_tastes": None,
    },
}


def get_plan_entitlements(plan_tier: Any) -> dict[str, Any]:
    """Resolve persisted billing tiers to Basic or Premium product entitlements."""
    tier = getattr(plan_tier, "value", plan_tier)
    return PLAN_ENTITLEMENTS["PREMIUM" if str(tier).upper() == "PRO" else "BASIC"]


def get_policy_text() -> str:
    return YOGA_STUDIO_POLICY_HEBREW
