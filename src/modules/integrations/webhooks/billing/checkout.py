# src/routers/billing/checkout.py
import logging
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database.models import AuditLog, PlanTier, SubscriptionStatus, User
from src.core.database.session import get_db
from src.core.security.dependencies import get_current_user
from src.core.security.pii import mask_phone
from src.modules.integrations.adapters.aggregator import number_aggregator
from src.modules.integrations.adapters.billing import grow_service

router = APIRouter(tags=["Billing - Checkout"])
logger = logging.getLogger("BillingCheckout")

PLAN_BASE_PRICES_ILS: dict[str, float] = {
    "STARTER": 99.00,
    "PRO": 199.00,
}

# Supports both partial percentage discounts (1..99) and full cost-zeroing coupons (100)
ACTIVE_COUPONS: dict[str, dict] = {
    "FREE100": {
        "plan": "PRO",
        "discount_percent": 100,
        "days": 30,
        "desc": "100% Free Trial Upgrade",
    },
    "LAUNCH2026": {
        "plan": "PRO",
        "discount_percent": 100,
        "days": 30,
        "desc": "Launch Special (100% Off)",
    },
    "VIP_SHAY": {"plan": "PRO", "discount_percent": 100, "days": 365, "desc": "VIP Full Access"},
    "SAVE50": {"plan": "PRO", "discount_percent": 50, "days": 30, "desc": "50% Off First Month"},
    "STARTER50": {
        "plan": "STARTER",
        "discount_percent": 50,
        "days": 30,
        "desc": "50% Off Starter Plan",
    },
}


class CouponRequest(BaseModel):
    coupon_code: str = Field(..., min_length=3, max_length=24, pattern="^[A-Za-z0-9_-]+$")


class CheckoutRequest(BaseModel):
    plan: str = Field(default="PRO", pattern="^(STARTER|PRO)$")
    coupon_code: str | None = Field(default=None, min_length=3, max_length=24)


def _calculate_discounted_price(
    target_plan: str, coupon_code: str | None
) -> tuple[float, float, dict | None]:
    base_price = PLAN_BASE_PRICES_ILS.get(target_plan.upper(), 199.00)
    if not coupon_code:
        return base_price, base_price, None

    normalized = coupon_code.upper().strip()
    benefit = ACTIVE_COUPONS.get(normalized)
    if not benefit:
        raise HTTPException(status_code=400, detail="Invalid or expired coupon code")

    # Expiration check
    expires_at = benefit.get("expires_at")
    if expires_at and datetime.now(UTC) > expires_at:
        raise HTTPException(status_code=400, detail="Coupon has expired")

    # Max uses / Exhausted check
    max_uses = benefit.get("max_uses")
    used_count = benefit.get("used_count", 0)
    if max_uses is not None and used_count >= max_uses:
        raise HTTPException(status_code=400, detail="Coupon usage limit reached")

    discount_pct = benefit.get("discount_percent", 100)
    if not isinstance(discount_pct, (int, float)) or discount_pct <= 0 or discount_pct > 100:
        raise HTTPException(status_code=400, detail="Invalid coupon discount percentage")

    base_dec = Decimal(str(base_price))
    factor = Decimal(str(100 - discount_pct)) / Decimal(100)
    final_price = float((base_dec * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    final_price = max(0.0, final_price)
    return base_price, final_price, benefit


@router.post("/create-payment")
async def create_checkout_session(
    payload: CheckoutRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Generates a Meshulam/Grow payment link for STARTER or PRO, applying any valid coupon discount.
    If a 100% coupon reduces cost to 0, upgrades immediately without payment gateway redirect.
    """
    target_plan = (payload.plan if payload else "PRO").upper()
    coupon_code = payload.coupon_code.upper().strip() if (payload and payload.coupon_code) else None

    base_price, final_price, benefit = _calculate_discounted_price(target_plan, coupon_code)
    logger.info(
        f"Initiating checkout for User {user.id}: plan={target_plan}, base={base_price}, final={final_price}"
    )

    if final_price <= 0.0:
        db_user = db.query(User).filter(User.id == user.id).first() or db.merge(user)
        tier_enum = PlanTier.PRO if target_plan == "PRO" else PlanTier.STARTER
        db_user.plan_tier = tier_enum
        db_user.subscription_status = SubscriptionStatus.ACTIVE
        db_user.grace_period_ends_at = None
        db.flush()

        # Automatic WhatsApp Number Assignment (Stage 3)
        user_display_name = getattr(db_user, "full_name", getattr(db_user, "name", "Customer"))
        provisioning_details = {}
        if not db_user.assigned_phone_number and tier_enum == PlanTier.PRO:
            try:
                cheapest_option = number_aggregator.find_cheapest_number(country_code="IL")
                if cheapest_option:
                    phone_number = cheapest_option["number"]
                    provider_name = cheapest_option["provider"]
                    purchased_sid = number_aggregator.provision_number(
                        provider_name=provider_name,
                        phone_number=phone_number,
                        friendly_name=f"Tenant {user_display_name} Line",
                    )
                    if purchased_sid:
                        db_user.assigned_phone_number = phone_number
                        provisioning_details = {
                            "assigned_number": phone_number,
                            "provider": provider_name,
                            "monthly_cost": cheapest_option.get("price_monthly"),
                        }
                        logger.info(
                            f"✨ Auto-provisioned WhatsApp number {mask_phone(phone_number)} for user {db_user.email}"
                        )
            except Exception as prov_err:
                logger.error(
                    f"❌ Phone auto-provisioning error for user {db_user.email}: {prov_err}"
                )

        audit_details = {
            "coupon_code": coupon_code,
            "plan": tier_enum.value,
            "final_price": 0.0,
        }
        if provisioning_details:
            audit_details.update(provisioning_details)

        db.add(
            AuditLog(
                user_id=str(db_user.id),
                action="COUPON_ZERO_COST_ACTIVATION",
                details=audit_details,
            )
        )
        db.commit()
        db.refresh(db_user)
        return {
            "status": "activated",
            "payment_required": False,
            "original_price": base_price,
            "final_price": 0.0,
            "plan": db_user.plan_tier.value,
            "assigned_phone_number": db_user.assigned_phone_number,
            "message": "Coupon reduced cost to 0 ILS. Subscription activated immediately.",
        }

    description = f"My-Leads AI - {target_plan} Plan Subscription"
    if coupon_code:
        description += f" (Coupon: {coupon_code})"

    base_redirect = settings.BASE_URL.rstrip("/")
    success_url = f"{base_redirect}/dashboard/billing?status=success"
    cancel_url = f"{base_redirect}/dashboard/billing?status=cancelled"

    payment_res = await grow_service.create_payment_page(
        amount=final_price,
        description=description,
        customer_name=user.name,
        customer_phone=user.assigned_phone_number or "0500000000",
        user_id=str(user.id),
        success_url=success_url,
        cancel_url=cancel_url,
    )

    if payment_res.get("status") == 1:
        return {
            "status": "pending_payment",
            "payment_required": True,
            "original_price": base_price,
            "final_price": final_price,
            "discount_percent": benefit["discount_percent"] if benefit else 0,
            "payment_url": payment_res.get("url"),
        }
    raise HTTPException(status_code=500, detail="Failed to initialize payment gateway.")


@router.post("/webhook/grow")
async def grow_payment_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Receives server-to-server confirmation from Meshulam and upgrades subscription upon payment.
    """
    try:
        data = await request.form()

        payment_status = data.get("status")
        user_id = data.get("custom_field_1")
        transaction_id = data.get("transaction_id")
        amount = data.get("sum")

        logger.info(f"Received Grow Webhook. Status: {payment_status}, User: {user_id}")

        if str(payment_status) == "1" and user_id:
            user = db.query(User).filter(User.id == user_id).first()
            if user:
                user.plan_tier = PlanTier.PRO
                user.subscription_status = SubscriptionStatus.ACTIVE
                user.grace_period_ends_at = None
                db.flush()

                # Automatic WhatsApp Number Assignment (Stage 3)
                user_display_name = getattr(user, "full_name", getattr(user, "name", "Customer"))
                provisioning_details = {}
                if not user.assigned_phone_number:
                    try:
                        cheapest_option = number_aggregator.find_cheapest_number(country_code="IL")
                        if cheapest_option:
                            phone_number = cheapest_option["number"]
                            provider_name = cheapest_option["provider"]
                            purchased_sid = number_aggregator.provision_number(
                                provider_name=provider_name,
                                phone_number=phone_number,
                                friendly_name=f"Tenant {user_display_name} Line",
                            )
                            if purchased_sid:
                                user.assigned_phone_number = phone_number
                                provisioning_details = {
                                    "assigned_number": phone_number,
                                    "provider": provider_name,
                                    "monthly_cost": cheapest_option.get("price_monthly"),
                                }
                                logger.info(
                                    f"✨ Auto-provisioned WhatsApp number {mask_phone(phone_number)} for user {user.email}"
                                )
                    except Exception as prov_err:
                        logger.error(
                            f"❌ Phone auto-provisioning error for user {user.email}: {prov_err}"
                        )

                audit_details = {
                    "transaction_id": transaction_id,
                    "amount": amount,
                    "provider": "Grow/Meshulam",
                }
                if provisioning_details:
                    audit_details.update(provisioning_details)

                new_log = AuditLog(
                    user_id=str(user.id),
                    action="SUBSCRIPTION_PAID",
                    details=audit_details,
                )
                db.add(new_log)
                db.commit()

                logger.info(
                    f"💰 User {user.email} upgraded to PRO via Grow Webhook. TXN: {transaction_id}"
                )
                return {"status": "success", "message": "Subscription activated."}
            logger.error(f"Webhook matched unknown User ID: {user_id}")

        return {
            "status": "ignored",
            "message": "Not a successful transaction or missing user ID.",
        }

    except Exception as e:
        db.rollback()
        logger.error(f"🔥 Webhook Processing Error: {e}")
        raise HTTPException(status_code=400, detail="Webhook processing failed")


@router.post("/apply-coupon")
@router.post("/redeem-coupon")
async def redeem_coupon(
    payload: CouponRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Applies a coupon code:
    - 100% discount coupons immediately upgrade the tenant (lifting the FREE 1-lead limit).
    - Partial discount coupons (<100%) calculate the reduced price and return a discounted checkout quote.
    """
    code = payload.coupon_code.upper().strip()

    if code not in ACTIVE_COUPONS:
        raise HTTPException(status_code=400, detail="Invalid or expired coupon code")

    benefit = ACTIVE_COUPONS[code]

    # Expiration check
    expires_at = benefit.get("expires_at")
    if expires_at and datetime.now(UTC) > expires_at:
        raise HTTPException(status_code=400, detail="Coupon has expired")

    # Max uses / Exhausted check
    max_uses = benefit.get("max_uses")
    used_count = benefit.get("used_count", 0)
    if max_uses is not None and used_count >= max_uses:
        raise HTTPException(status_code=400, detail="Coupon usage limit reached")

    # Single-use replay check: check if this user already redeemed this coupon
    if max_uses == 1:
        existing_redemption = (
            db.query(AuditLog)
            .filter(
                AuditLog.user_id == str(user.id),
                AuditLog.action.in_(["COUPON_REDEEMED", "COUPON_ZERO_COST_ACTIVATION"]),
            )
            .all()
        )
        for log in existing_redemption:
            if log.details and log.details.get("coupon_code") == code:
                raise HTTPException(status_code=400, detail="Coupon already redeemed by this user")

    target_plan_name = benefit["plan"].upper()
    discount_pct = benefit.get("discount_percent", 100)
    if not isinstance(discount_pct, (int, float)) or discount_pct <= 0 or discount_pct > 100:
        raise HTTPException(status_code=400, detail="Invalid coupon discount percentage")

    base_price = PLAN_BASE_PRICES_ILS.get(target_plan_name, 199.00)
    base_dec = Decimal(str(base_price))
    factor = Decimal(str(100 - discount_pct)) / Decimal(100)
    final_price = float((base_dec * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    final_price = max(0.0, final_price)

    if discount_pct < 100:
        return {
            "status": "discount_applied",
            "activated": False,
            "coupon_code": code,
            "target_plan": target_plan_name,
            "discount_percent": discount_pct,
            "original_price": base_price,
            "final_price": final_price,
            "desc": benefit["desc"],
            "message": f"Coupon applied: {discount_pct}% discount ({final_price:.2f} ILS instead of {base_price:.2f} ILS).",
        }

    try:
        db_user = db.query(User).filter(User.id == user.id).first() or db.merge(user)
        target_enum = PlanTier.PRO if target_plan_name == "PRO" else PlanTier.STARTER
        if (
            db_user.plan_tier == target_enum
            and db_user.subscription_status == SubscriptionStatus.ACTIVE
        ):
            return {
                "status": "success",
                "activated": True,
                "message": f"Plan is already {target_enum.value}",
                "plan": db_user.plan_tier.value,
                "original_price": base_price,
                "final_price": 0.0,
            }

        db_user.plan_tier = target_enum
        db_user.subscription_status = SubscriptionStatus.ACTIVE
        db.flush()

        # Automatic WhatsApp Number Assignment (Stage 3)
        user_display_name = getattr(db_user, "full_name", getattr(db_user, "name", "Customer"))
        if not db_user.assigned_phone_number and target_enum == PlanTier.PRO:
            try:
                cheapest_option = number_aggregator.find_cheapest_number(country_code="IL")
                if cheapest_option:
                    phone_number = cheapest_option["number"]
                    provider_name = cheapest_option["provider"]
                    purchased_sid = number_aggregator.provision_number(
                        provider_name=provider_name,
                        phone_number=phone_number,
                        friendly_name=f"Tenant {user_display_name} Line",
                    )
                    if purchased_sid:
                        db_user.assigned_phone_number = phone_number
                        logger.info(
                            f"Auto-provisioned WhatsApp number {mask_phone(phone_number)} for user {db_user.id}"
                        )
            except Exception as prov_err:
                logger.error(f"Phone auto-provisioning error for user {db_user.id}: {prov_err}")

        new_log = AuditLog(
            user_id=str(db_user.id),
            action="COUPON_REDEEMED",
            details={
                "coupon_code": code,
                "discount_percent": discount_pct,
                "final_price": 0.0,
                "plan": target_enum.value,
            },
        )
        db.add(new_log)
        db.commit()
        db.refresh(db_user)

        logger.info(
            f"✅ COUPON SUCCESS: User {db_user.id} upgraded to {target_enum.value} (0 ILS)."
        )

        return {
            "status": "success",
            "activated": True,
            "assigned_phone_number": db_user.assigned_phone_number,
            "message": f"Coupon applied! Cost reduced to 0 ILS. You are now a {target_enum.value} member.",
            "plan": db_user.plan_tier.value,
            "discount_percent": discount_pct,
            "original_price": base_price,
            "final_price": 0.0,
            "desc": benefit["desc"],
        }

    except Exception as e:
        db.rollback()
        logger.error(f"Database error during coupon redemption: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
