# Configure Celery delivery, serialization, and time budgets for experiment workers.
from celery import Celery

from backend.app.core.config import get_settings

settings = get_settings()
celery_app = Celery("triguard", broker=settings.redis_url, include=["workers.task_runner.tasks"])

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_ignore_result=True,

    # Limit reservations per execution slot so long experiments do not monopolize the queue.
    worker_prefetch_multiplier=1,
    task_acks_late=True,

    task_time_limit=270,
    task_soft_time_limit=240,
    broker_connection_retry_on_startup=True,
)
