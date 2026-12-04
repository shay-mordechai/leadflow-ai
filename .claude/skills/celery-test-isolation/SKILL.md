---
name: celery-test-isolation
description: Isolate Celery background tasks and Redis/AMQP broker calls in unit and security tests so pytest never attempts live broker connections (127.0.0.1:5672 or 6379). Use when writing or debugging tests for Celery tasks, webhooks, or async workers.
---

1. Never allow unit or SQLite tests to connect to live RabbitMQ/AMQP (`127.0.0.1:5672`) or live Redis (`127.0.0.1:6379`).
2. Patch the concrete Celery task's `.delay` or `.apply_async` method directly at its import/definition site in `src/modules/...` (not generic `celery_app.send_task` when `.delay()` is called directly).
3. Assert both the queue/task invocation arguments (`queue="realtime_chat"` / `"audio_queue"` / `"mutations"`, task kwargs) AND execute the underlying task function directly in tests to verify database side effects and `FORCE RLS` tenant context.
