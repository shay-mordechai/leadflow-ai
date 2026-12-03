import logging

from celery import Celery
from celery.schedules import crontab

from src.core.config import settings

# Initialize Celery Application and include all task modules
celery_app = Celery(
    "leadflow_tasks",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "src.modules.active_closing.audio_tasks",
        "src.core.monitoring.backup_tasks",
        "src.modules.integrations.adapters.billing_tasks",
        "src.modules.active_closing.followup_tasks",
        "src.modules.fast_response.marketing_advisor",
        "src.modules.fast_response.retention_tasks",
        "src.modules.active_closing.telephony_tasks",
        "src.core.monitoring.watchdog_tasks",
    ],
)

# Configure Celery serialization, reliability guarantees, and periodic schedules (Beat)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    # Prevent memory leaks (memory optimization per child process)
    worker_max_tasks_per_child=50,
    # Prevent stuck audio/network tasks from freezing worker processes
    task_soft_time_limit=300,
    task_time_limit=360,
    task_routes={
        "process_audio_message": {"queue": "audio_queue"},
        "process_post_call_recording": {"queue": "audio_queue"},
        "src.modules.active_closing.audio_tasks.process_audio_message": {"queue": "audio_queue"},
        "src.modules.active_closing.telephony_tasks.process_post_call_recording": {
            "queue": "audio_queue"
        },
        "src.modules.fast_response.marketing_advisor.dispatch_weekly_marketing_digests": {
            "queue": "rag_read"
        },
        "src.modules.fast_response.marketing_advisor.dispatch_weekly_marketing_reports": {
            "queue": "mutations"
        },
        "src.modules.fast_response.marketing_advisor.precompute_tenant_marketing_report": {
            "queue": "mutations"
        },
        "src.modules.fast_response.marketing_advisor.analyze_tenant_marketing": {
            "queue": "rag_read"
        },
        "src.modules.fast_response.marketing_advisor.deliver_marketing_digest": {
            "queue": "mutations"
        },
        "src.modules.fast_response.marketing_advisor.dispatch_weekly_content_discovery": {
            "queue": "rag_read"
        },
        "src.modules.fast_response.marketing_advisor.discover_tenant_content": {
            "queue": "rag_read"
        },
        "src.modules.fast_response.marketing_advisor.persist_content_suggestions": {
            "queue": "mutations"
        },
        "send_post_call_whatsapp": {"queue": "mutations"},
        "rag_*": {"queue": "rag_read"},
        "*.rag_*": {"queue": "rag_read"},
        "*": {"queue": "default"},
    },
    beat_schedule={
        "run-production-watchdog": {
            "task": "run_production_watchdog",
            "schedule": crontab(minute="*/5"),  # Every 5 minutes
        },
        "purge-expired-tenant-data": {
            "task": "purge_expired_tenant_data",
            "schedule": crontab(minute=0),  # Hourly cleanup
        },
        "send-trial-cutoff-alerts": {
            "task": "send_trial_cutoff_alerts",
            "schedule": crontab(minute=15, hour="*/6"),  # Every 6 hours
        },
        "run-smart-followups": {
            "task": "src.modules.active_closing.followup_tasks.process_smart_followups",
            "schedule": crontab(minute=0),  # Hourly check for stale leads
        },
        "run-daily-backup": {
            "task": "src.core.monitoring.backup_tasks.run_backup",
            "schedule": crontab(hour=2, minute=0),  # Daily at 02:00 AM
        },
        "send-personalized-appointment-reminders": {
            "task": "src.modules.active_closing.followup_tasks.send_personalized_appointment_reminders",
            "schedule": crontab(minute="*/30"),  # Every 30 minutes
        },
        "weekly-marketing-advisor-digest": {
            "task": "src.modules.fast_response.marketing_advisor.dispatch_weekly_marketing_digests",
            "schedule": crontab(minute=0, hour=8, day_of_week=1),  # Mondays at 08:00 AM UTC
        },
        "weekly-marketing-report": {
            "task": "src.modules.fast_response.marketing_advisor.dispatch_weekly_marketing_reports",
            "schedule": crontab(minute=30, hour=7, day_of_week=1),  # Mondays at 07:30 AM UTC
        },
        "weekly-content-discovery": {
            "task": "src.modules.fast_response.marketing_advisor.dispatch_weekly_content_discovery",
            "schedule": crontab(
                minute=0, hour=7, day_of_week=0
            ),  # Sundays at 07:00 AM UTC (09:00 IST)
        },
    },
)

logger = logging.getLogger("CeleryWorker")


@celery_app.task(name="ping_test")
def ping_test(message: str):
    """Verify that the Celery worker is listening and processing tasks."""
    logger.info("PONG! Received message: %s", message)
    return f"Processed: {message}"
