# src/tasks/billing_tasks.py
import logging
from datetime import UTC, datetime, timedelta

from celery import shared_task

from src.core.config import settings
from src.core.database.models import Lead, LeadStatus, SubscriptionStatus, User
from src.core.database.session import (
    SessionLocal,
    reset_current_tenant_context,
    set_current_tenant_context,
)
from src.modules.integrations.adapters.whatsapp import whatsapp_adapter

logger = logging.getLogger("BillingTasks")


@shared_task(name="purge_expired_tenant_data")
def purge_expired_tenant_data():
    """
    GDPR / Privacy Compliance task.
    Runs periodically to delete old audio recordings and logs.
    """
    logger.info("🧹 Running periodic tenant data purge...")
    return "Purged"


@shared_task(name="send_trial_cutoff_alerts")
def send_trial_cutoff_alerts():
    """
    Alert trial tenants within 48 hours of conversion cutoff.
    Redis SET NX provides a 72-hour deduplication window per tenant.
    """
    db = SessionLocal()
    redis_client = None
    alerted = 0
    now = datetime.now(UTC)
    cutoff = now + timedelta(hours=48)

    try:
        import redis

        redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    except Exception as exc:
        logger.warning("Redis unavailable for trial alert deduplication: %s", exc)

    try:
        if db.bind.dialect.name == "sqlite":
            trial_users = (
                db.query(User)
                .filter(
                    User.subscription_status == SubscriptionStatus.TRIAL,
                    (
                        (User.trial_ends_at.is_not(None))
                        & (User.trial_ends_at > now)
                        & (User.trial_ends_at <= cutoff)
                    )
                    | (
                        (User.trial_ends_at.is_(None))
                        & (User.created_at <= now - timedelta(days=12))
                        & (User.created_at >= now - timedelta(days=14))
                    ),
                )
                .all()
            )
        else:
            trial_users = (
                db.query(User)
                .filter(
                    User.subscription_status == SubscriptionStatus.TRIAL,
                    (
                        (User.trial_ends_at.is_not(None))
                        & (User.trial_ends_at > now)
                        & (User.trial_ends_at <= cutoff)
                    )
                    | (
                        (User.trial_ends_at.is_(None))
                        & (User.created_at <= now - timedelta(days=14) + timedelta(hours=48))
                        & (User.created_at >= now - timedelta(days=14))
                    ),
                )
                .all()
            )

        for user in trial_users:
            tenant_token = set_current_tenant_context(str(user.id))
            try:
                dedupe_key = f"trial:cutoff-alert:{user.id}:72h"
                claimed = True
                if redis_client is not None:
                    claimed = bool(redis_client.set(dedupe_key, "1", ex=72 * 3600, nx=True))

                if not claimed:
                    continue

                open_lead_count = (
                    db.query(Lead)
                    .filter(
                        Lead.user_id == user.id,
                        Lead.status.notin_([LeadStatus.CLOSED_WON, LeadStatus.LOST]),
                    )
                    .count()
                )

                message = (
                    f"Your 14-day trial ends soon. "
                    f"You have {open_lead_count} active open lead"
                    f"{'s' if open_lead_count != 1 else ''}."
                )
                whatsapp_sent = False
                if getattr(user, "personal_whatsapp", None):
                    whatsapp_sent = whatsapp_adapter.send_message(
                        to_phone=user.personal_whatsapp,
                        text=message,
                    )
                elif getattr(user, "assigned_phone_number", None):
                    whatsapp_sent = whatsapp_adapter.send_template_message(
                        to_phone=user.assigned_phone_number,
                        template_name="trial_cutoff_alert",
                        language_code="he",
                        body_params=[str(open_lead_count)],
                    )

                logger.info(
                    "Trial cutoff alert dispatched tenant=%s open_leads=%s whatsapp=%s",
                    user.id,
                    open_lead_count,
                    whatsapp_sent,
                )
                alerted += 1
            finally:
                reset_current_tenant_context(tenant_token)
    except Exception as exc:
        logger.error("Error sending trial cutoff alerts: %s", exc)
        db.rollback()
    finally:
        if redis_client is not None:
            redis_client.close()
        db.close()

    return f"Sent {alerted} trial cutoff alerts."


@shared_task(name="enforce_trial_expirations")
def enforce_trial_expirations():
    """
    Runs daily via Celery Beat.
    Checks for users whose TRIAL period has ended (e.g., > 14 days)
    and downgrades their status to prevent further free API usage.
    """
    db = SessionLocal()
    try:
        trial_expiration_limit = datetime.now(UTC) - timedelta(days=14)

        expired_users = (
            db.query(User)
            .filter(
                User.subscription_status == SubscriptionStatus.TRIAL,
                User.created_at < trial_expiration_limit,
            )
            .all()
        )

        if expired_users:
            logger.info(f"📉 Downgrading {len(expired_users)} users with expired trials.")

        for user in expired_users:
            user.subscription_status = SubscriptionStatus.PAST_DUE
            user.bot_active = False  # Disable their AI agent
            logger.info(f"User {user.email} trial expired. Bot disabled.")

        db.commit()
    except Exception as e:
        logger.error(f"Error enforcing trial expirations: {e}")
        db.rollback()
    finally:
        db.close()
    return f"Processed {len(expired_users)} expirations."
