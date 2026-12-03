# src/routers/webhooks/meshulam.py
import hashlib
import hmac
import logging
import os
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fpdf import FPDF
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database.models import (
    AuditLog,
    PaymentTransaction,
    PlanTier,
    SubscriptionStatus,
    User,
)
from src.core.database.session import get_db
from src.core.security.pii import mask_phone
from src.modules.integrations.adapters.aggregator import number_aggregator
from src.modules.integrations.adapters.email import email_service

router = APIRouter(tags=["Webhooks - Meshulam"])
logger = logging.getLogger("MeshulamWebhook")


def verify_meshulam_signature(data: dict, api_key: str) -> bool:
    """
    Validates HMAC-SHA256 signature to prevent webhook spoofing.
    Uses constant-time comparison to mitigate timing attacks.
    """
    received_sig = data.get("signature") or data.get("hash")
    if not received_sig:
        return False

    data_str = f"{data.get('transactionId', '')}{data.get('sum', '')}{data.get('status', '')}"
    expected_sig = hmac.new(api_key.encode(), data_str.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected_sig, received_sig)


def generate_invoice_pdf(transaction_id: str, amount: str, user_name: str, user_email: str) -> str:
    """
    Generates a PDF tax invoice/receipt for the successful transaction.
    """
    pdf = FPDF()
    pdf.add_page()

    pdf.set_font("Arial", "B", 24)
    pdf.set_text_color(79, 70, 229)

    pdf.cell(200, 20, txt="TAX INVOICE / RECEIPT", ln=True, align="C")
    pdf.set_text_color(50, 50, 50)
    pdf.set_font("Arial", "B", 14)
    pdf.cell(200, 10, txt="MyLeads AI Ltd.", ln=True, align="C")

    pdf.ln(10)

    pdf.set_font("Arial", size=12)
    current_date = datetime.now(UTC).strftime("%B %d, %Y")

    details = [
        f"Date: {current_date}",
        f"Invoice Number: INV-{transaction_id}",
        f"Billed To: {user_name} ({user_email})",
        "",
        "Description: MyLeads AI - PRO Plan (Monthly Subscription)",
        f"Total Amount Paid: NIS {amount}.00",
        "",
        "Status: PAID IN FULL",
        "Payment Method: Credit Card via Meshulam",
    ]

    for line in details:
        if "Total Amount" in line or "Status" in line:
            pdf.set_font("Arial", "B", 12)
        else:
            pdf.set_font("Arial", size=12)
        pdf.cell(200, 8, txt=line, ln=True, align="L")

    pdf.ln(20)
    pdf.set_font("Arial", "I", 10)
    pdf.set_text_color(150, 150, 150)
    pdf.cell(
        200,
        10,
        txt="Thank you for your business. This is a computer-generated document.",
        ln=True,
        align="C",
    )

    os.makedirs("temp", exist_ok=True)
    file_path = f"temp/Invoice_{transaction_id}.pdf"

    pdf.output(file_path)
    return file_path


@router.post("/notify")
async def meshulam_payment_notify(request: Request, db: Session = Depends(get_db)):
    """
    Handles payment notifications from Meshulam (IPN).
    Enforces signature validation, idempotency checks, user mapping, and PDF receipt dispatch.
    """
    try:
        form_data = await request.form()
        data = dict(form_data)
        transaction_id = data.get("transactionId") or data.get("id") or data.get("transaction_id")

        if not transaction_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Transaction ID missing"
            )

        logger.info(f"Received Meshulam IPN. Transaction ID: {transaction_id}")

        # 1. Security: Signature Validation
        if settings.MESHULAM_API_KEY and settings.MESHULAM_API_KEY != "MOCK_API_KEY":
            if not verify_meshulam_signature(data, settings.MESHULAM_API_KEY):
                logger.error(
                    f"❌ SECURITY ALERT: Invalid or missing Meshulam signature for transaction {transaction_id}"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Invalid Meshulam Signature",
                )

        payment_status = str(data.get("status", "")).lower()
        amount = data.get("sum", "0")
        raw_user_id = data.get("customField1") or data.get("custom_field_1")
        customer_email = data.get("email")

        # 2. Idempotency Check: Prevent double processing of the same transaction
        existing_tx = (
            db.query(PaymentTransaction)
            .filter(PaymentTransaction.transaction_id == str(transaction_id))
            .first()
        )
        if existing_tx:
            logger.info(f"🛡️ Idempotency Shield: Transaction {transaction_id} already processed.")
            return {"status": "ok", "message": "Already processed"}

        # 3. Resolve User via customField1 (UUID) or fallback to email
        user = None
        if raw_user_id:
            try:
                user = db.query(User).filter(User.id == raw_user_id).first()
            except Exception:
                pass

        if not user and customer_email:
            user = db.query(User).filter(User.email == customer_email.lower()).first()

        if not user:
            logger.error(
                f"Meshulam Webhook: User mapping not found for transaction {transaction_id}"
            )
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        # Safely extract user name to prevent AttributeError
        user_display_name = getattr(user, "full_name", getattr(user, "name", "Customer"))

        # 4. SUCCESSFUL PAYMENT
        if payment_status in ["1", "success", "approved"]:
            # Register transaction token for idempotency
            new_tx = PaymentTransaction(
                user_id=user.id,
                transaction_id=str(transaction_id),
                amount=int(float(amount or 0)),
                status="SUCCESS",
            )
            db.add(new_tx)

            # Upgrade user state atomically and clear any existing grace period
            user.plan_tier = PlanTier.PRO
            user.subscription_status = SubscriptionStatus.ACTIVE
            user.grace_period_ends_at = None
            db.flush()

            # Automatic WhatsApp Number Assignment (Stage 3)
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
                        else:
                            logger.warning(
                                f"⚠️ Auto-provisioning failed for user {user.email}: provider returned no SID"
                            )
                    else:
                        logger.warning(
                            f"⚠️ No available phone numbers found for auto-provisioning user {user.email}"
                        )
                except Exception as prov_err:
                    logger.error(
                        f"❌ Phone auto-provisioning error for user {user.email}: {prov_err}"
                    )

            # Audit log entry
            audit_details = {
                "transaction_id": transaction_id,
                "amount": amount,
                "provider": "Meshulam",
            }
            if provisioning_details:
                audit_details.update(provisioning_details)

            audit_log = AuditLog(
                user_id=str(user.id),
                action="SUBSCRIPTION_PAID",
                details=audit_details,
            )
            db.add(audit_log)
            db.commit()

            logger.info(
                f"✅ SUCCESS: User {user.email} upgraded to PRO via Meshulam Tx {transaction_id}"
            )

            # Generate PDF Invoice & Dispatch
            pdf_path = generate_invoice_pdf(
                transaction_id=str(transaction_id),
                amount=str(amount),
                user_name=user_display_name,
                user_email=user.email,
            )

            try:
                await email_service.send_payment_receipt(to_email=user.email, pdf_path=pdf_path)
            except Exception as email_err:
                logger.error(f"Failed to send payment receipt email: {email_err}")

            if os.path.exists(pdf_path):
                try:
                    os.remove(pdf_path)
                except Exception:
                    pass

            return {"status": "success", "transaction": transaction_id}

        # 5. FAILED PAYMENT (DUNNING & GRACE PERIOD)
        elif payment_status in ["2", "failed", "rejected", "declined", "canceled", "cancelled"]:
            logger.warning(
                f"💳 Payment failed for User {user.email}. Initiating Dunning & 24h Grace Period."
            )

            user.subscription_status = SubscriptionStatus.PAST_DUE

            # CRITICAL FIX: Only set 24h grace period if they are not already in one
            if user.grace_period_ends_at is None:
                user.grace_period_ends_at = datetime.now(UTC) + timedelta(hours=24)

            audit_log = AuditLog(
                user_id=str(user.id),
                action="SUBSCRIPTION_PAYMENT_FAILED",
                details={
                    "transaction_id": str(transaction_id),
                    "amount": str(amount),
                },
            )
            db.add(audit_log)
            db.commit()

            try:
                if hasattr(email_service, "send_dunning_email"):
                    await email_service.send_dunning_email(
                        to_email=user.email, user_name=user_display_name
                    )
            except Exception as mail_err:
                logger.error(f"Failed to send dunning email: {mail_err}")

            return {"status": "success", "message": "Dunning process initiated"}

        return {"status": "ignored", "reason": "incomplete_status"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"🔥 Meshulam Webhook Failure: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Webhook processing failed"
        )
